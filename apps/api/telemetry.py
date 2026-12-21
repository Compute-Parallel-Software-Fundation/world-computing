from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

ModelHash = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
Zone = Annotated[str, Field(pattern=r"^[A-Z]{2}(-[A-Z0-9]{1,8})?$")]


class Sample(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    cpu: str = Field(min_length=1, max_length=160, pattern=r"^[^\p{C}]+$")
    cores: int = Field(ge=1, le=65536)
    cpu_percent: float = Field(ge=0, le=100)
    ram_mib: int = Field(gt=0, le=2**31 - 1)
    available_mib: int = Field(ge=0, le=2**31 - 1)
    disk_free_mib: int = Field(ge=0, le=2**40)
    latency_ms: float = Field(ge=0, le=60000)
    gpu: str | None = Field(
        default=None, min_length=1, max_length=80, pattern=r"^[^\p{C}]+$"
    )
    vram_total_mib: int = Field(ge=0, le=1048576)
    vram_free_mib: int = Field(ge=0, le=1048576)
    gpu_percent: int | None = Field(default=None, ge=0, le=100)
    power_w: float | None = Field(default=None, ge=0, le=5000)
    temperature_c: int | None = Field(default=None, ge=-50, le=200)
    model_sha256: ModelHash | None = None
    zone: Zone | None = None

    @model_validator(mode="after")
    def capacities(self) -> Self:
        if (
            self.available_mib > self.ram_mib
            or self.vram_free_mib > self.vram_total_mib
        ):
            raise ValueError("Capacité incohérente")
        if not self.gpu and (
            self.vram_total_mib
            or self.gpu_percent is not None
            or self.temperature_c is not None
            or self.power_w is not None
        ):
            raise ValueError("GPU absent")
        return self


class Placement(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    backend: Literal["cpu", "nvidia"]
    zone: Zone | None = None
    ram_mib: int = Field(gt=0, le=2**31 - 1)
    vram_mib: int = Field(ge=0, le=1048576)

    @model_validator(mode="after")
    def backend_memory(self) -> Self:
        if (self.backend == "cpu") != (self.vram_mib == 0):
            raise ValueError("Mémoire incompatible avec le matériel demandé")
        return self


class ReplicaPlan(Placement):
    model_sha256: ModelHash
    replicas: int = Field(ge=1, le=3)
