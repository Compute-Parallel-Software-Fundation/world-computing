import asyncio
import hashlib
import json
import logging
import os
import secrets
from datetime import UTC, datetime, timedelta
from typing import Annotated, Literal, Never, Self
from uuid import UUID, uuid4

from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import delete, func, select, text
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from database import Node, engine
from distribution import Dispatcher, DistributedAnswer, Performance
from inference import MODEL, Answer, LocalPrompt, Prompt, generate
from monitoring import (
    History,
    ModelRate,
    Snapshot,
    history,
    lifespan,
    model_rates,
    snapshot,
    track,
)
from telemetry import Placement, ReplicaPlan, Sample, Zone

admin = os.environ["OCN_ADMIN_TOKEN"]
if len(admin) < 43 or not admin.isascii() or not admin.isprintable() or " " in admin:
    raise RuntimeError(
        "Jeton opérateur invalide : générer 32 octets aléatoires en hexadécimal."
    )

app = FastAPI(
    title="OpenCompute Network — registre privé", version="1.0", lifespan=lifespan
)
dispatcher: Dispatcher | None = None
prefix = "/api/v1"
auth = HTTPBearer(auto_error=False)
Credential = Annotated[HTTPAuthorizationCredentials | None, Depends(auth)]


def audit(event: str, node: UUID | None = None) -> None:
    logging.getLogger("uvicorn.error").info(
        json.dumps({"event": event, "node": str(node)})
    )


def deny() -> Never:
    audit("access_denied")
    raise HTTPException(401, "Accès refusé", headers={"WWW-Authenticate": "Bearer"})


def operator(key: Credential) -> None:
    if not key or not secrets.compare_digest(key.credentials.encode(), admin.encode()):
        deny()


@app.get(
    prefix + "/models",
    dependencies=[Depends(operator)],
    summary="Lister les modèles configurés",
)
def models(response: Response) -> list[str]:
    response.headers["Cache-Control"] = "no-store"
    return [os.getenv("OCN_MODEL_LABEL", MODEL)] if os.getenv("OCN_LLAMA_KEY") else []


@app.post(
    prefix + "/inference",
    dependencies=[Depends(operator)],
    summary="Générer une réponse sur le coordinateur local",
)
async def inference(body: LocalPrompt, response: Response) -> Answer:
    response.headers["Cache-Control"] = "no-store"
    async with track(False) as task:
        answer = await asyncio.to_thread(generate, body)
        task.complete(answer)
        return answer


@app.get(
    prefix + "/inference/agents",
    dependencies=[Depends(operator)],
    summary="Lister les agents de calcul libres pour ce modèle",
)
async def agents(response: Response) -> list[str]:
    response.headers["Cache-Control"] = "no-store"
    return dispatcher.available() if dispatcher else []


class RemotePrompt(Prompt):
    scope: Literal["trusted"]
    zone: Zone | None = None


async def current_samples() -> dict[UUID, Sample]:
    machines = await asyncio.to_thread(nodes, Response())
    return {n.id: n.telemetry for n in machines if n.online and n.telemetry}


@app.get(prefix + "/models/rates", dependencies=[Depends(operator)])
def rates(response: Response) -> list[ModelRate]:
    response.headers["Cache-Control"] = "no-store"
    return model_rates()


class CatalogEntry(BaseModel):
    label: str
    digest: str
    size: int | None
    device: str | None
    replicas: int
    ready: bool


@app.get(prefix + "/models/catalog", dependencies=[Depends(operator)])
async def catalog(response: Response) -> list[CatalogEntry]:
    response.headers["Cache-Control"] = "no-store"
    digest = os.getenv("OCN_MODEL_SHA256") if os.getenv("OCN_LLAMA_KEY") else None
    entries: dict[str, CatalogEntry] = {}
    if digest:
        entries[digest] = CatalogEntry(
            label=os.getenv("OCN_MODEL_LABEL", MODEL),
            digest=digest,
            size=int(os.environ["OCN_MODEL_BYTES"]),
            device=os.environ["OCN_MODEL_DEVICE"],
            replicas=0,
            ready=True,
        )
    for sample in (await current_samples()).values():
        key = sample.model_sha256
        if not key:
            continue
        if key not in entries:
            entries[key] = CatalogEntry(
                label="GGUF déclaré",
                digest=key,
                size=None,
                device=None,
                replicas=0,
                ready=False,
            )
        entries[key].replicas += 1
    return list(entries.values())


@app.post(
    prefix + "/inference/distributed",
    dependencies=[Depends(operator)],
    summary="Transmettre cette question aux agents approuvés, avec une seule réattribution",
)
async def distributed(body: RemotePrompt, response: Response) -> DistributedAnswer:
    if dispatcher is None:
        raise HTTPException(503, "Distribution désactivée")
    response.headers["Cache-Control"] = "no-store"
    async with track(True) as task:
        answer = await dispatcher.dispatch(
            Prompt(prompt=body.prompt, max_tokens=body.max_tokens),
            task.assign,
            zone=body.zone,
            readings=current_samples,
        )
        task.complete(answer)
        return answer


@app.get(
    prefix + "/monitoring",
    dependencies=[Depends(operator)],
    summary="Suivre les tâches et les agents de calcul",
)
async def monitoring(response: Response) -> Snapshot:
    response.headers["Cache-Control"] = "no-store"
    states: dict[str, str] = {}
    if dispatcher:
        free = dispatcher.available()
        for name, peer in dispatcher.peers.items():
            states[name] = (
                "busy" if peer.pending else "free" if name in free else "stale"
            )
    return await asyncio.to_thread(snapshot, states)


@app.get(
    prefix + "/monitoring/history",
    dependencies=[Depends(operator)],
    summary="Consulter les mesures agrégées",
)
def performance(response: Response, minutes: int = 1440) -> History:
    if minutes not in (15, 60, 1440):
        raise HTTPException(422, "Durée attendue : 15, 60 ou 1440 minutes")
    response.headers["Cache-Control"] = "no-store"
    return history(minutes)


@app.exception_handler(RequestValidationError)
async def invalid(_: Request, exc: RequestValidationError) -> JSONResponse:
    return JSONResponse(status_code=422, content={"detail": "Données invalides"})


@app.exception_handler(OperationalError)
async def unavailable(_: Request, exc: OperationalError) -> JSONResponse:
    audit("database_unavailable")
    return JSONResponse(status_code=503, content={"detail": "Base indisponible"})


class Profile(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=True)
    name: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_-]{0,47}$")
    gpu: str | None = Field(
        default=None, min_length=1, max_length=80, pattern=r"^[^\p{C}]+$"
    )
    vram_total_mib: int = Field(ge=0, le=1048576)

    @model_validator(mode="after")
    def check_gpu(self) -> Self:
        if self.vram_total_mib and not self.gpu:
            raise ValueError("GPU manquant")
        return self


class Registration(BaseModel):
    id: UUID
    token: str
    expires_at: datetime


class Heartbeat(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    vram_free_mib: int = Field(ge=0, le=1048576)


class Status(Profile):
    id: UUID
    last_seen: datetime | None
    vram_free_mib: int | None
    online: bool
    telemetry: Sample | None = None


@app.get(prefix + "/health", summary="Vérifier le registre")
def health() -> dict[str, str]:
    with Session(engine) as db:
        if db.scalar(text("SELECT to_regclass('nodes')")) is None:
            raise HTTPException(503, "Migration requise")
    return {"status": "ok"}


@app.post(
    prefix + "/nodes/register",
    status_code=201,
    dependencies=[Depends(operator)],
    summary="Inscrire un nœud de confiance",
)
def register(profile: Profile, response: Response) -> Registration:
    response.headers["Cache-Control"] = "no-store"
    with Session(engine) as db, db.begin():
        # Sérialiser la vérification du plafond et l'insertion.
        db.execute(text("LOCK TABLE nodes IN SHARE ROW EXCLUSIVE MODE"))
        db.execute(delete(Node).where(Node.expires_at <= datetime.now(UTC)))
        if db.scalar(select(Node.id).where(Node.name == profile.name)):
            raise HTTPException(409, "Alias déjà inscrit")
        if (db.scalar(select(func.count()).select_from(Node)) or 0) >= 3:
            raise HTTPException(409, "Trois nœuds déjà inscrits")
        result = Registration(
            id=uuid4(),
            token=secrets.token_urlsafe(32),
            expires_at=datetime.now(UTC) + timedelta(hours=1),
        )
        db.add(
            Node(
                **profile.model_dump(),
                id=result.id,
                expires_at=result.expires_at,
                token_hash=hashlib.sha256(result.token.encode()).digest(),
            )
        )
    audit("registered", result.id)
    return result


@app.post(
    prefix + "/nodes/{node_id}/heartbeat",
    status_code=204,
    summary="Signaler la présence et la mémoire libre",
)
def heartbeat(node_id: UUID, body: Heartbeat, key: Credential) -> Response:
    if not key:
        deny()
    digest = hashlib.sha256(key.credentials.encode()).digest()
    with Session(engine) as db, db.begin():
        node = db.get(Node, node_id, with_for_update=True)
        now = datetime.now(UTC)
        if (
            not node
            or node.expires_at <= now
            or not secrets.compare_digest(digest, node.token_hash)
        ):
            deny()
        if body.vram_free_mib > node.vram_total_mib:
            raise HTTPException(422, "Mémoire libre supérieure à la capacité")
        if node.last_seen and now - node.last_seen < timedelta(seconds=2):
            raise HTTPException(429, "Signal trop fréquent")
        node.last_seen = now
        node.vram_free_mib = body.vram_free_mib
    return Response(status_code=204)


@app.get(
    prefix + "/nodes", dependencies=[Depends(operator)], summary="Consulter les nœuds"
)
def nodes(response: Response) -> list[Status]:
    response.headers["Cache-Control"] = "no-store"
    with Session(engine) as db:
        rows = db.scalars(select(Node).order_by(Node.name)).all()
        now = datetime.now(UTC)
        return [
            Status(
                id=n.id,
                name=n.name,
                gpu=n.gpu,
                vram_total_mib=n.vram_total_mib,
                last_seen=n.last_seen,
                vram_free_mib=n.vram_free_mib,
                telemetry=Sample.model_validate(n.telemetry)
                if n.telemetry is not None
                else None,
                online=n.expires_at > now
                and n.last_seen is not None
                and now - n.last_seen < timedelta(seconds=60),
            )
            for n in rows
        ]


def rank_nodes(
    body: Placement, available: list[Status], model_sha256: str | None = None
) -> list[Status]:
    candidates: list[tuple[float, str, Status]] = []
    for node in available:
        sample = node.telemetry
        if not node.online or not sample or sample.available_mib < body.ram_mib:
            continue
        if body.zone and sample.zone != body.zone:
            continue
        if model_sha256 is not None and sample.model_sha256 != model_sha256:
            continue
        if body.backend == "nvidia" and (
            not sample.gpu or sample.vram_free_mib < body.vram_mib
        ):
            continue
        metric = (
            dispatcher.metrics.get(node.name, Performance())
            if dispatcher
            else Performance()
        )
        candidates.append(
            (-metric.score(sample, body.backend == "cpu"), node.name, node)
        )
    return [item[2] for item in sorted(candidates, key=lambda item: item[:2])]


@app.post(
    prefix + "/scheduler/preview",
    dependencies=[Depends(operator)],
    summary="Proposer une machine sans réserver ni exécuter de tâche",
)
def preview(body: Placement, response: Response) -> Status:
    ranked = rank_nodes(body, nodes(response))
    if not ranked:
        raise HTTPException(409, "Aucune machine compatible disponible")
    return ranked[0]


@app.post(
    prefix + "/scheduler/replicas",
    dependencies=[Depends(operator)],
    summary="Planifier des requêtes indépendantes sur des copies identiques du GGUF",
)
def replicas(body: ReplicaPlan, response: Response) -> list[Status]:
    ranked = rank_nodes(body, nodes(response), body.model_sha256)
    if len(ranked) < body.replicas:
        raise HTTPException(
            409, f"Répliques compatibles : {len(ranked)} sur {body.replicas} demandées"
        )
    return ranked[: body.replicas]
