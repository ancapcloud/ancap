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


class CabinetItemPublic(BaseModel):
    id: str
    name: str
    kind: str
    status: str
    last_seen_at: datetime | None = None
    os_name: str | None = None
    detail: str | None = None


class CabinetConnectionsPublic(BaseModel):
    devices: list[CabinetItemPublic] = Field(default_factory=list)
    ai: list[CabinetItemPublic] = Field(default_factory=list)
    empty: bool
    accounting_rate: str = "1 EUR = 100 ACP"
    notes: list[str] = Field(default_factory=list)
