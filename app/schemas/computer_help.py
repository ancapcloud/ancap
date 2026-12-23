"""Paid computer and server help schemas."""
from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field


class ComputerHelpCatalogPublic(BaseModel):
    title: str
    summary: str
    price_eur: str
    charge_acp: str
    accounting_rate: str
    includes: list[str]
    safety: list[str]
    commands_note: str
    installs: list[str] = []


class ComputerHelpOrderCreate(BaseModel):
    confirm_charge: bool = False
    target: Literal["computer", "server"] = "computer"


class ComputerHelpCommandsPublic(BaseModel):
    command_code: str
    windows: str
    linux: str
    macos: str


class ComputerHelpInstallerPublic(BaseModel):
    filename: str
    download_url: str
    run: str


class ComputerHelpInstallersPublic(BaseModel):
    command_code: str
    windows: ComputerHelpInstallerPublic
    linux: ComputerHelpInstallerPublic
    macos: ComputerHelpInstallerPublic


class ComputerHelpOrderPublic(BaseModel):
    id: str
    status: str
    target: str
    price_eur: str
    charge_acp: str
    paid_at: datetime | None
    commands: ComputerHelpCommandsPublic
    installers: ComputerHelpInstallersPublic


class ComputerHelpCheckRequest(BaseModel):
    target: Literal["computer", "server"] = "computer"
    facts: dict[str, Any] | None = None


class ComputerHelpCheckPublic(BaseModel):
    target: str
    needed: list[dict[str, Any]]
    findings: list[dict[str, Any]]
    summary: str


class ComputerHelpCleanupPreviewRequest(BaseModel):
    candidates: list[dict[str, Any]] = Field(default_factory=list)


class ComputerHelpCleanupPreviewPublic(BaseModel):
    preview_id: str
    items: list[dict[str, Any]]
    skipped: list[dict[str, Any]]
    confirm_phrase: str
    note: str


class ComputerHelpCleanupConfirmRequest(BaseModel):
    preview_id: str
    confirm: bool = False
    confirm_phrase: str = ""


class ComputerHelpCleanupConfirmPublic(BaseModel):
    accepted: bool
    preview_id: str
    items: list[dict[str, Any]]
    note: str


class ComputerHelpReportCreate(BaseModel):
    target: Literal["computer", "server"] = "computer"
    os_name: str | None = None
    check: dict[str, Any] = Field(default_factory=dict)
    cleanup: dict[str, Any] = Field(default_factory=dict)
    facts: dict[str, Any] = Field(default_factory=dict)


class ComputerHelpReportPublic(BaseModel):
    id: str
    target: str
    os_name: str | None
    summary: str
    payload: dict[str, Any]
    created_at: datetime


class ComputerHelpUsagePublic(BaseModel):
    id: str
    command_code: str | None
    action: str
    os_name: str | None
    source: str
    created_at: datetime


class ComputerHelpMePublic(BaseModel):
    paid: bool
    latest_order: ComputerHelpOrderPublic | None
    latest_report: ComputerHelpReportPublic | None
    usage: list[ComputerHelpUsagePublic]


class ComputerHelpManifestPublic(BaseModel):
    command_code: str
    files: list[dict[str, str]]
    sources: list[str]
    nodes: list[str]
