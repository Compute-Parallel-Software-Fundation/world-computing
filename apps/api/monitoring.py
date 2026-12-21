"""Historique borné des mesures et des générations, sans contenu utilisateur."""

import asyncio
import logging
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from fastapi import FastAPI
from pydantic import BaseModel, ConfigDict
from sqlalchemy import delete, func, select, text, update
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from database import Generation, Node, Reading, engine
from inference import Answer

logger = logging.getLogger("uvicorn.error")
RETENTION = timedelta(hours=24)


def cleanup(restart: bool = False) -> None:
    cutoff = datetime.now(UTC) - RETENTION
    with Session(engine) as db, db.begin():
        db.execute(delete(Reading).where(Reading.recorded_at < cutoff))
        db.execute(delete(Generation).where(Generation.started_at < cutoff))
        db.execute(
            delete(Node).where(
                Node.expires_at < datetime.now(UTC), Node.last_seen < cutoff
            )
        )
        if restart:
            db.execute(
                update(Generation)
                .where(Generation.state == "running")
                .values(state="interrupted")
            )


async def maintain() -> None:
    while True:
        await asyncio.sleep(60)
        try:
            await asyncio.to_thread(cleanup)
        except SQLAlchemyError:
            logger.exception("Échec de la purge des données de supervision")


@asynccontextmanager
async def retention(*, restart: bool = False) -> AsyncIterator[None]:
    await asyncio.to_thread(cleanup, restart)
    async with asyncio.TaskGroup() as group:
        maintenance = group.create_task(maintain())
        try:
            yield
        finally:
            maintenance.cancel()


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    async with retention(restart=True):
        yield


class Tracking:
    def __init__(self, distributed: bool):
        self.row = Generation(
            id=uuid4(),
            started_at=datetime.now(UTC),
            state="running",
            distributed=distributed,
            model_digest=None if distributed else os.getenv("OCN_MODEL_SHA256"),
            model_device=None if distributed else os.getenv("OCN_MODEL_DEVICE"),
            agents=[],
        )

    def save(self) -> None:
        try:
            with Session(engine) as db, db.begin():
                db.merge(self.row)
        except SQLAlchemyError:
            logger.exception("Impossible d'enregistrer la tâche de supervision")

    async def assign(self, name: str) -> None:
        self.row.agents = [*self.row.agents, name]
        await asyncio.to_thread(self.save)

    def complete(self, answer: Answer) -> None:
        self.row.state = "completed"
        self.row.latency_ms = answer.latency_ms
        self.row.tokens = answer.tokens
        self.row.tokens_per_second = answer.tokens_per_second


@asynccontextmanager
async def track(distributed: bool) -> AsyncIterator[Tracking]:
    task = Tracking(distributed)
    await asyncio.to_thread(task.save)
    try:
        yield task
    finally:
        if task.row.state == "running":
            task.row.state = "failed"
            task.row.latency_ms = round(
                (datetime.now(UTC) - task.row.started_at).total_seconds() * 1000
            )
        await asyncio.to_thread(task.save)


class ModelRate(BaseModel):
    digest: str
    device: str
    samples: int
    speed: float


def model_rates() -> list[ModelRate]:
    with Session(engine) as db:
        rows = db.execute(
            select(
                Generation.model_digest,
                Generation.model_device,
                func.count(),
                func.avg(Generation.tokens_per_second),
            )
            .where(
                Generation.started_at >= datetime.now(UTC) - RETENTION,
                Generation.state == "completed",
                Generation.distributed.is_(False),
                Generation.tokens_per_second.is_not(None),
                Generation.model_digest.is_not(None),
                Generation.model_device.is_not(None),
            )
            .group_by(Generation.model_digest, Generation.model_device)
            .order_by(func.avg(Generation.tokens_per_second).desc())
        )
        return [
            ModelRate(digest=digest, device=device, samples=count, speed=speed)
            for digest, device, count, speed in rows
            if digest and device
        ]


class Activity(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    started_at: datetime
    state: str
    distributed: bool
    agents: list[str]
    tokens: int | None
    latency_ms: int | None
    tokens_per_second: float | None


class Snapshot(BaseModel):
    agents: dict[str, str]
    tasks: list[Activity]
    completed: int
    failed: int
    running: int


def snapshot(agents: dict[str, str]) -> Snapshot:
    cutoff = datetime.now(UTC) - RETENTION
    with Session(engine) as db:
        recent = Generation.started_at >= cutoff
        counts = {
            state: count
            for state, count in db.execute(
                select(Generation.state, func.count())
                .where(recent)
                .group_by(Generation.state)
            )
        }
        tasks = db.scalars(
            select(Generation)
            .where(recent)
            .order_by(
                (Generation.state == "running").desc(), Generation.started_at.desc()
            )
            .limit(30)
        )
        return Snapshot(
            agents=agents,
            tasks=[Activity.model_validate(t) for t in tasks],
            completed=counts.get("completed", 0),
            running=counts.get("running", 0),
            failed=counts.get("failed", 0) + counts.get("interrupted", 0),
        )


class Point(BaseModel):
    at: datetime
    watts: float | None
    cpu: float | None
    gpu: float | None
    speed: float | None
    latency: float | None


class History(BaseModel):
    energy_wh: float | None
    points: list[Point]


def history(minutes: int) -> History:
    now = datetime.now(UTC)
    start = now - timedelta(minutes=minutes)
    step = timedelta(seconds={15: 10, 60: 30, 1440: 600}[minutes])
    # Un pas par machine avant la somme : une sonde plus rapide ne doit pas peser davantage.
    query = text("""
        WITH samples AS (
            SELECT date_bin(:step, recorded_at, :start) AS at, node_id,
                   avg(power_w) AS watts, avg(cpu_percent) AS cpu, avg(gpu_percent) AS gpu
            FROM readings WHERE recorded_at BETWEEN :start AND :now
            GROUP BY 1, 2
        ), hardware AS (
            SELECT at, sum(watts) AS watts, avg(cpu) AS cpu, avg(gpu) AS gpu
            FROM samples GROUP BY at
        ), performance AS (
            SELECT date_bin(:step, started_at, :start) AS at,
                   avg(tokens_per_second) AS speed, avg(latency_ms) AS latency
            FROM generations WHERE started_at BETWEEN :start AND :now AND state='completed'
            GROUP BY 1
        )
        SELECT at, watts, cpu, gpu, speed, latency
        FROM generate_series(:start, :now - :step, :step) AS bins(at)
        LEFT JOIN hardware USING (at) LEFT JOIN performance USING (at) ORDER BY at
    """)
    energy = text("""
        WITH intervals AS (
            SELECT power_w, lag(power_w) OVER w AS previous,
                   extract(epoch FROM recorded_at - lag(recorded_at) OVER w) AS seconds
            FROM readings WHERE recorded_at BETWEEN :start AND :now
            WINDOW w AS (PARTITION BY node_id ORDER BY recorded_at)
        )
        SELECT sum((power_w + previous) * seconds / 7200.0)
        FROM intervals WHERE seconds BETWEEN 0 AND 60
    """)
    params = {"start": start, "now": now, "step": step}
    with Session(engine) as db:
        points = [
            Point.model_validate(row) for row in db.execute(query, params).mappings()
        ]
        return History(energy_wh=db.scalar(energy, params), points=points)
