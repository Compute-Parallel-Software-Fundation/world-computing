"""Répliques privées : un canal sortant par agent, une tâche à la fois."""

import asyncio
import hashlib
import logging
import secrets
import ssl
import subprocess
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from pathlib import Path
from uuid import UUID

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field

from inference import Answer, Prompt, generate
from private_tls import check_address, server_credentials
from telemetry import ModelHash, Sample, Zone

PORT = 9444
LEASE = 95
MAX_FRAME = 65536
logger = logging.getLogger("uvicorn.error")


class Frame(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", allow_inf_nan=False)
    attempt: str = Field(pattern=r"^[a-f0-9]{32}$")


class Job(Frame):
    model_sha256: ModelHash
    request: Prompt


class Reply(Frame):
    answer: Answer | None


class DistributedAnswer(Answer):
    agent: str
    attempts: int


@dataclass
class Peer:
    writer: asyncio.StreamWriter
    seen: float
    attempt: str = ""
    pending: asyncio.Future[Answer | None] | None = None
    identity: UUID | None = None


@dataclass
class Performance:
    successes: int = 0
    failures: int = 0
    speed: float | None = None

    def score(self, sample: Sample | None, cpu: bool = False) -> float:
        # Lissage pour ne pas surclasser une machine après un seul succès.
        reliability = (self.successes + 2) / (self.successes + self.failures + 3)
        throughput = (
            self.speed / (self.speed + 10)
            if self.speed is not None and not cpu
            else 0.5
        )
        if sample is None:
            return 0.35 * reliability + 0.25 * throughput
        capacity = sample.available_mib if cpu else sample.vram_free_mib
        load = sample.cpu_percent if cpu else sample.gpu_percent
        return (
            0.35 * reliability
            + 0.25 * throughput
            + 0.15 * capacity / (capacity + 4096)
            + 0.15 * 50 / (50 + sample.latency_ms)
            + 0.10 * (1 - (load if load is not None else 50) / 100)
        )


async def write_frame(writer: asyncio.StreamWriter, data: bytes) -> None:
    if len(data) > MAX_FRAME:
        raise ValueError("Trame trop longue")
    writer.write(data + b"\n")
    await asyncio.wait_for(writer.drain(), 5)


class Dispatcher:
    def __init__(self, digest: str):
        self.digest = digest
        self.peers: dict[str, Peer] = {}
        self.metrics: dict[str, Performance] = {}

    def available(self) -> list[str]:
        return [
            name
            for name, peer in self.peers.items()
            if peer.pending is None
            and not peer.writer.is_closing()
            and time.monotonic() - peer.seen < 20
        ]

    async def listen(
        self, host: str, folder: Path, aliases: list[str]
    ) -> asyncio.Server:
        check_address(host)
        context, allowed = server_credentials(folder, aliases)

        async def accept(
            reader: asyncio.StreamReader, writer: asyncio.StreamWriter
        ) -> None:
            cert = writer.get_extra_info("ssl_object").getpeercert(binary_form=True)
            name = allowed.get(cert)
            peer = Peer(writer, time.monotonic())
            try:
                if not name or name in self.peers:
                    return
                peer.identity = UUID(bytes=hashlib.sha256(cert).digest()[:16])
                hello = await asyncio.wait_for(reader.readline(), 5)
                if hello != f"OCN/1 {self.digest}\n".encode() or name in self.peers:
                    logger.warning(
                        "Agent refusé : modèle incompatible ou doublon (%s)", name
                    )
                    return
                self.peers[name] = peer
                await write_frame(writer, b"OK")
                logger.info("Agent de calcul connecté : %s", name)
                while True:
                    try:
                        data = await asyncio.wait_for(reader.readline(), 20)
                    except TimeoutError:
                        if peer.pending or time.monotonic() - peer.seen < 20:
                            continue
                        raise
                    if not data:
                        break
                    peer.seen = time.monotonic()
                    if data == b"PING\n":
                        await write_frame(writer, b"PONG")
                        continue
                    reply = Reply.model_validate_json(data)
                    if (
                        not peer.pending
                        or peer.pending.done()
                        or reply.attempt != peer.attempt
                    ):
                        raise ValueError("Réponse inattendue")
                    peer.pending.set_result(reply.answer)
            except (ValueError, OSError):
                logger.warning("Canal de calcul interrompu : %s", name)
            finally:
                if name and self.peers.get(name) is peer:
                    del self.peers[name]
                    logger.info("Agent de calcul déconnecté : %s", name)
                if peer.pending and not peer.pending.done():
                    peer.pending.set_result(None)
                writer.close()

        return await asyncio.start_server(
            accept,
            host,
            PORT,
            ssl=context,
            limit=MAX_FRAME,
            ssl_handshake_timeout=5,
            ssl_shutdown_timeout=3,
            backlog=8,
        )

    async def dispatch(
        self,
        body: Prompt,
        on_assign: Callable[[str], Awaitable[None]] | None = None,
        *,
        zone: Zone | None = None,
        readings: Callable[[], Awaitable[dict[UUID, Sample]]] | None = None,
    ) -> DistributedAnswer:
        start = time.monotonic()
        tried: set[str] = set()
        for attempt in (1, 2):
            samples = await readings() if readings else {}
            scores = {}
            for alias in self.available():
                if alias in tried:
                    continue
                identity = self.peers[alias].identity
                sample = samples.get(identity) if identity else None
                if zone and (not sample or sample.zone != zone):
                    continue
                if (
                    sample
                    and sample.model_sha256
                    and sample.model_sha256 != self.digest
                ):
                    continue
                metric = self.metrics.setdefault(alias, Performance())
                scores[alias] = metric.score(sample) if readings else 0.0
            name = max(scores, key=scores.__getitem__, default=None)
            if name is None:
                if not tried:
                    raise HTTPException(503, "Aucun agent compatible libre")
                break
            tried.add(name)
            # Réservation sans await ; rotation en cas d'égalité.
            peer = self.peers.pop(name)
            self.peers[name] = peer
            peer.attempt = secrets.token_hex(16)
            pending = asyncio.get_running_loop().create_future()
            peer.pending = pending
            job = Job(attempt=peer.attempt, model_sha256=self.digest, request=body)
            logger.info("Affectation à %s, tentative %d", name, attempt)
            completed = False
            try:
                async with asyncio.timeout(LEASE):
                    if on_assign:
                        await on_assign(name)
                    await write_frame(peer.writer, job.model_dump_json().encode())
                    answer = await pending
                if answer is not None and answer.tokens <= body.max_tokens:
                    completed = True
                    metric = self.metrics[name]
                    metric.successes += 1
                    if answer.tokens_per_second is not None:
                        metric.speed = (
                            answer.tokens_per_second
                            if metric.speed is None
                            else 0.7 * metric.speed + 0.3 * answer.tokens_per_second
                        )
                    return DistributedAnswer(
                        text=answer.text,
                        tokens=answer.tokens,
                        truncated=answer.truncated,
                        tokens_per_second=answer.tokens_per_second,
                        latency_ms=round((time.monotonic() - start) * 1000),
                        agent=name,
                        attempts=attempt,
                    )
            except OSError:
                logger.warning("Connexion ou bail expiré : %s", name)
            finally:
                peer.pending = None
                if not completed:
                    self.metrics[name].failures += 1
                    peer.writer.close()
        raise HTTPException(502, "Génération interrompue, aucune réponse complète")


async def work(
    host: str, folder: Path, digest: str, engine: subprocess.Popen[bytes]
) -> None:
    check_address(host)
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.minimum_version = ssl.TLSVersion.TLSv1_3
    context.verify_flags |= ssl.VERIFY_X509_PARTIAL_CHAIN
    context.load_verify_locations(cafile=str(folder / "server.crt"))
    context.load_cert_chain(folder / "agent.crt", folder / "agent.key")
    while True:
        if engine.poll() is not None:
            raise SystemExit("Moteur llama.cpp arrêté")
        try:
            reader, writer = await asyncio.wait_for(
                asyncio.open_connection(
                    host, PORT, ssl=context, server_hostname=host, limit=MAX_FRAME
                ),
                10,
            )
            try:
                await write_frame(writer, f"OCN/1 {digest}".encode())
                if await asyncio.wait_for(reader.readline(), 5) != b"OK\n":
                    raise SystemExit(
                        "Agent refusé : vérifier le certificat, le modèle et les doublons"
                    )
                logger.info("Agent prêt, Ctrl+C pour arrêter")
                waiting = False
                while True:
                    try:
                        data = await asyncio.wait_for(reader.readline(), 8)
                    except TimeoutError:
                        if engine.poll() is not None:
                            raise SystemExit("Moteur llama.cpp arrêté") from None
                        if waiting:
                            raise ConnectionError("Coordinateur silencieux") from None
                        await write_frame(writer, b"PING")
                        waiting = True
                        continue
                    if not data:
                        raise ConnectionError("Coordinateur déconnecté")
                    waiting = False
                    if data == b"PONG\n":
                        continue
                    job = Job.model_validate_json(data)
                    if job.model_sha256 != digest:
                        raise ValueError("Modèle incompatible")
                    if engine.poll() is not None:
                        raise SystemExit("Moteur llama.cpp arrêté")
                    try:
                        answer = await asyncio.to_thread(generate, job.request)
                    except HTTPException as error:
                        logger.warning("Échec de génération : %s", error.status_code)
                        answer = None
                    reply = Reply(attempt=job.attempt, answer=answer)
                    await write_frame(writer, reply.model_dump_json().encode())
            finally:
                writer.close()
        except ssl.SSLCertVerificationError:
            raise SystemExit("Certificat du coordinateur invalide") from None
        except ValueError:
            raise SystemExit("Message de calcul non valide") from None
        except OSError:
            logger.warning("Coordinateur indisponible, reconnexion dans 5 s")
            await asyncio.sleep(5)
