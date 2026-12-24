"""Signed-in cabinet listing of stored device and AI connections."""
from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


CabinetDeviceKind = Literal[
    "compute_node",
    "installed_computer",
    "installer_activity",
    "mobile_device",
]
CabinetAiKind = Literal["ai_connection", "marketplace_model", "local_model"]


class CabinetModelPublic(BaseModel):
    id: str
    name: str
    source: str | None = None
    status: str | None = None


class CabinetItemPublic(BaseModel):
    id: str
    name: str
    kind: str
    status: str
    last_seen_at: datetime | None = None
    os_name: str | None = None
    detail: str | None = None
    hostname: str | None = None
    latency_ms: int | None = None
    disk_free_gb: float | None = None
    memory_mb: int | None = None
    memory_used_mb: int | None = None
    models: list[CabinetModelPublic] = Field(default_factory=list)
    earned_acp: str | None = None
    estimated_acp: str | None = None
    verified_jobs: int | None = None
    start_command: str | None = None
    details_href: str | None = None
    paused: bool | None = None
    dropped: bool | None = None
    drop_reason: str | None = None
    continues_on_remaining_nodes: bool | None = None
    ceiling_cpu_percent: int | None = None
    ceiling_ram_spare_mb: int | None = None
    ceiling_jobs_per_day: int | None = None
    ceiling_hour_start: int | None = None
    ceiling_hour_end: int | None = None
    actions: list[str] = Field(default_factory=list)


class CabinetConnectionsPublic(BaseModel):
    devices: list[CabinetItemPublic] = Field(default_factory=list)
    ai: list[CabinetItemPublic] = Field(default_factory=list)
    empty: bool
    accounting_rate: str = "1 EUR = 100 ACP"
    notes: list[str] = Field(default_factory=list)
    continues_on_remaining_nodes: bool = True
    coordinator_available: bool = True
    remaining_nodes: int | None = None
