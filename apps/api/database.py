import os
from datetime import datetime
from uuid import UUID

from sqlalchemy import JSON, DateTime, String, create_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

engine = create_engine(
    os.environ["DATABASE_URL"],
    pool_pre_ping=True,
    hide_parameters=True,
    connect_args={"connect_timeout": 4},
)


class Base(DeclarativeBase):
    pass


class Node(Base):
    __tablename__ = "nodes"
    id: Mapped[UUID] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(48), unique=True)
    gpu: Mapped[str | None] = mapped_column(String(80))
    vram_total_mib: Mapped[int]
    vram_free_mib: Mapped[int | None]
    last_seen: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    token_hash: Mapped[bytes]
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    telemetry: Mapped[dict[str, object] | None] = mapped_column(JSON)


class Reading(Base):
    __tablename__ = "readings"
    recorded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), primary_key=True
    )
    node_id: Mapped[UUID] = mapped_column(primary_key=True)
    cpu_percent: Mapped[float]
    gpu_percent: Mapped[int | None]
    power_w: Mapped[float | None]


class Generation(Base):
    __tablename__ = "generations"
    id: Mapped[UUID] = mapped_column(primary_key=True)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    state: Mapped[str] = mapped_column(String(16))
    distributed: Mapped[bool]
    agents: Mapped[list[str]] = mapped_column(JSON)
    latency_ms: Mapped[int | None]
    tokens: Mapped[int | None]
    tokens_per_second: Mapped[float | None]
    model_digest: Mapped[str | None] = mapped_column(String(64))
    model_device: Mapped[str | None] = mapped_column(String(64))
