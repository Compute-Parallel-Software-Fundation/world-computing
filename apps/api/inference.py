"""Adaptateur local pour llama-server. Une seule génération simultanée."""

import json
import os
import threading
import time
from http.client import HTTPConnection
from http.client import HTTPException as TransportError

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field, ValidationError

PORT = 58081
MODEL = "ocn-local"
slot = threading.Lock()


class Prompt(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=True)
    prompt: str = Field(min_length=1, max_length=1024)
    max_tokens: int = Field(default=128, ge=1, le=256)


class Turn(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=True)
    question: str = Field(min_length=1, max_length=1024)
    reply: str = Field(min_length=1, max_length=32768)


class LocalPrompt(Prompt):
    history: list[Turn] = Field(default_factory=list, max_length=4)


def messages(body: Prompt) -> list[dict[str, str]]:
    result: list[dict[str, str]] = []
    if isinstance(body, LocalPrompt):
        budget = 2800 - len(body.prompt.encode())
        for turn in reversed(body.history):
            budget -= len(turn.question.encode()) + len(turn.reply.encode())
            if budget < 0:
                break
            result[:0] = [
                {"role": "user", "content": turn.question},
                {"role": "assistant", "content": turn.reply},
            ]
    result.append({"role": "user", "content": body.prompt})
    return result


class Answer(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", allow_inf_nan=False)
    text: str = Field(min_length=1, max_length=32768, pattern=r"\S")
    tokens: int = Field(ge=0, le=256)
    latency_ms: int = Field(ge=0)
    tokens_per_second: float | None = Field(ge=0)
    truncated: bool


class Message(BaseModel):
    content: str = Field(max_length=32768)


class Choice(BaseModel):
    message: Message
    finish_reason: str


class Usage(BaseModel):
    completion_tokens: int = Field(ge=0, le=256)


class Timings(BaseModel):
    predicted_per_second: float | None = Field(default=None, ge=0, allow_inf_nan=False)


class Completion(BaseModel):
    choices: list[Choice] = Field(min_length=1, max_length=1)
    usage: Usage
    timings: Timings | None = None


def generate(body: Prompt) -> Answer:
    key = os.getenv("OCN_LLAMA_KEY")
    if not key:
        raise HTTPException(503, "Inférence locale désactivée")
    if not slot.acquire(blocking=False):
        raise HTTPException(429, "Une génération est déjà en cours")
    client = HTTPConnection("127.0.0.1", PORT, timeout=90)
    start = time.monotonic()
    try:
        client.request(
            "POST",
            "/v1/chat/completions",
            json.dumps(
                {
                    "model": MODEL,
                    "messages": messages(body),
                    "max_tokens": body.max_tokens,
                    "temperature": 0,
                    "stream": False,
                    "cache_prompt": False,
                }
            ),
            {"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
        )
        response = client.getresponse()
        if response.status in (400, 413):
            raise HTTPException(422, "Demande refusée par le modèle")
        if response.status != 200:
            raise HTTPException(502, "Échec de llama.cpp")
        raw = response.read(65537)
        if len(raw) > 65536:
            raise HTTPException(502, "Réponse trop volumineuse")
        result = Completion.model_validate_json(raw, strict=True)
        choice = result.choices[0]
        if (
            choice.finish_reason not in ("stop", "length")
            or not choice.message.content.strip()
        ):
            raise HTTPException(502, "Réponse vide ou interrompue")
        return Answer(
            text=choice.message.content,
            tokens=result.usage.completion_tokens,
            latency_ms=round((time.monotonic() - start) * 1000),
            tokens_per_second=result.timings.predicted_per_second
            if result.timings
            else None,
            truncated=choice.finish_reason == "length",
        )
    except TimeoutError:
        raise HTTPException(504, "Délai de génération dépassé") from None
    except (OSError, TransportError, ValidationError):
        raise HTTPException(502, "Moteur indisponible ou réponse invalide") from None
    finally:
        client.close()
        slot.release()
