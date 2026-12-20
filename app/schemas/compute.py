from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator


class Registration(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    name: str = Field(min_length=1, max_length=64)


class Metrics(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)
    cpu_percent: float = Field(ge=0, le=100)
    cpu_count: int = Field(ge=1, le=65536)
    ram_total_mb: int = Field(gt=0, le=10**10)
    ram_used_mb: int = Field(ge=0)
    gpu_percent: float | None = Field(default=None, ge=0, le=100)
    gpu_count: int | None = Field(default=None, ge=0, le=1024)

    @model_validator(mode="after")
    def valid(self):
        if self.ram_used_mb > self.ram_total_mb or (
            self.gpu_percent is not None and not self.gpu_count
        ):
            raise ValueError("Invalid resource usage")
        return self


class NodeView(BaseModel):
    id: UUID
    name: str
    enabled: bool
    online: bool
    seen_at: datetime | None
    metrics: Metrics | None
    verified_jobs: int
    estimated_acp: Decimal


class Registered(BaseModel):
    id: UUID
    token: str


class Enqueue(BaseModel):
    model_config = ConfigDict(extra="forbid")
    request_id: UUID


class Result(BaseModel):
    model_config = ConfigDict(extra="forbid")
    lease_id: UUID
    counts: dict[str, int] = Field(max_length=32)


class JobView(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    status: str
    attempts: int
    reward: dict | None


class Assignment(BaseModel):
    id: UUID
    lease_id: UUID
    lease_until: datetime
    text: str
