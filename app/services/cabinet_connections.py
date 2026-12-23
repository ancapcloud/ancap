"""List a signed-in user's stored devices and AI connections.

The cabinet only reports rows the backend already keeps. A finished installer
that uploaded a computer-help report is listed as an installed computer. File
downloads without a report are listed as installer activity without a hostname.
A registered compute node is a separate record.
"""
from __future__ import annotations

from datetime import timedelta
from typing import Any
from uuid import UUID

from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import (
    AIProviderListing,
    ComputerHelpCommand,
    ComputerHelpReport,
    ComputerHelpUsage,
    ComputeNode,
    MobileDevice,
    WorkflowConnection,
)
from app.schemas.cabinet import CabinetConnectionsPublic, CabinetItemPublic
from app.services.compute_clock import now
from app.services.hosted_models import HOSTED_KINDS, LISTING_KINDS

INSTALLER_ACTIONS = ("install_download", "installer_download")
AI_KINDS = tuple(dict.fromkeys((*HOSTED_KINDS, *LISTING_KINDS)))
ONLINE_WINDOW = timedelta(seconds=90)
NOTES = [
    "A computer that finished the installer is listed from the uploaded status report when that report exists.",
    "Installer file downloads without a report are listed without a hostname, because the backend never received one.",
    "A registered compute node is a separate record. The installer does not register a node by itself.",
    "Local models appear only after a registered node reports them.",
]


def _clip(value: Any, limit: int) -> str | None:
    if not isinstance(value, str):
        return None
    text = value.strip()
    if not text:
        return None
    return text[:limit]


def _facts(payload: Any) -> dict[str, Any]:
    if not isinstance(payload, dict):
        return {}
    facts = payload.get("facts")
    return facts if isinstance(facts, dict) else {}


def _node_status(node: ComputeNode) -> str:
    if not node.enabled:
        return "revoked"
    if node.seen_at is None:
        return "registered_never_seen"
    if node.seen_at > now() - ONLINE_WINDOW:
        return "online"
    return "offline"


def _report_key(hostname: str | None, os_name: str | None, report_id: str) -> str:
    if hostname:
        return f"host:{(os_name or '').lower()}:{hostname.lower()}"
    return f"report:{report_id}"


async def list_connections(session: AsyncSession, user_id: str) -> CabinetConnectionsPublic:
    devices: list[CabinetItemPublic] = []
    ai: list[CabinetItemPublic] = []

    nodes = (
        await session.execute(
            select(ComputeNode).where(ComputeNode.owner_id == user_id).order_by(ComputeNode.name, ComputeNode.id)
        )
    ).scalars().all()
    for node in nodes:
        devices.append(
            CabinetItemPublic(
                id=str(node.id),
                name=node.name,
                kind="compute_node",
                status=_node_status(node),
                last_seen_at=node.seen_at,
                detail="Registered compute node",
            )
        )
        metrics = node.metrics if isinstance(node.metrics, dict) else {}
        models = metrics.get("models") if isinstance(metrics.get("models"), list) else []
        for row in models:
            if not isinstance(row, dict):
                continue
            model_id = _clip(row.get("id"), 128)
            if not model_id:
                continue
            model_name = _clip(row.get("name"), 160) or model_id
            source = _clip(row.get("source"), 32)
            ai.append(
                CabinetItemPublic(
                    id=f"{node.id}:{model_id}",
                    name=model_name,
                    kind="local_model",
                    status=_node_status(node),
                    last_seen_at=node.seen_at,
                    detail=f"{node.name}" + (f" · {source}" if source else ""),
                )
            )
        loads = []
        if isinstance(node.benchmark, dict):
            raw_loads = node.benchmark.get("loads")
            if isinstance(raw_loads, list):
                loads = raw_loads
        seen_models = {
            item.id.split(":", 1)[-1]
            for item in ai
            if item.kind == "local_model" and item.id.startswith(f"{node.id}:")
        }
        for load in loads:
            if not isinstance(load, dict):
                continue
            model_id = _clip(load.get("model"), 128)
            if not model_id or model_id in seen_models:
                continue
            status = _clip(load.get("status"), 16) or "queued"
            ai.append(
                CabinetItemPublic(
                    id=f"{node.id}:load:{model_id}",
                    name=model_id,
                    kind="local_model",
                    status=status,
                    last_seen_at=node.seen_at,
                    detail=f"{node.name} · load",
                )
            )

    reports = (
        await session.execute(
            select(ComputerHelpReport)
            .where(ComputerHelpReport.user_id == user_id)
            .order_by(desc(ComputerHelpReport.created_at))
            .limit(100)
        )
    ).scalars().all()
    grouped: dict[str, ComputerHelpReport] = {}
    for report in reports:
        facts = _facts(report.payload)
        hostname = _clip(facts.get("hostname"), 120)
        key = _report_key(hostname, report.os_name, str(report.id))
        if key not in grouped:
            grouped[key] = report
    reported_os: set[str] = set()
    for report in grouped.values():
        facts = _facts(report.payload)
        hostname = _clip(facts.get("hostname"), 120)
        os_name = _clip(report.os_name, 16) or _clip(facts.get("os"), 16)
        if os_name:
            reported_os.add(os_name.lower())
        devices.append(
            CabinetItemPublic(
                id=str(report.id),
                name=hostname or (f"{os_name} computer" if os_name else "Installed computer"),
                kind="installed_computer",
                status="installed_unregistered",
                last_seen_at=report.created_at,
                os_name=os_name,
                detail="Installer finished and a status report was stored. This computer is not a registered compute node.",
            )
        )

    usage_rows = (
        await session.execute(
            select(ComputerHelpUsage, ComputerHelpCommand.command_code)
            .outerjoin(ComputerHelpCommand, ComputerHelpCommand.id == ComputerHelpUsage.command_id)
            .where(
                ComputerHelpUsage.user_id == user_id,
                ComputerHelpUsage.action.in_(INSTALLER_ACTIONS),
            )
            .order_by(desc(ComputerHelpUsage.created_at))
            .limit(100)
        )
    ).all()
    seen_installer: set[str] = set()
    for usage, _command_code in usage_rows:
        os_name = _clip(usage.os_name, 16)
        if not os_name:
            continue
        os_key = os_name.lower()
        if os_key in reported_os or os_key in seen_installer:
            continue
        seen_installer.add(os_key)
        devices.append(
            CabinetItemPublic(
                id=str(usage.id),
                name=f"{os_name} installer",
                kind="installer_activity",
                status="installer_files_downloaded",
                last_seen_at=usage.created_at,
                os_name=os_name,
                detail="Installer files were downloaded. No hostname was stored because no status report arrived.",
            )
        )

    try:
        user_uuid = UUID(str(user_id))
    except ValueError:
        user_uuid = None
    if user_uuid is not None:
        mobile_rows = (
            await session.execute(
                select(MobileDevice)
                .where(MobileDevice.user_id == user_uuid)
                .order_by(desc(MobileDevice.last_seen_at), desc(MobileDevice.created_at))
            )
        ).scalars().all()
        for device in mobile_rows:
            version = _clip(device.app_version, 16)
            devices.append(
                CabinetItemPublic(
                    id=str(device.id),
                    name=device.platform + (f" {version}" if version else ""),
                    kind="mobile_device",
                    status="active" if device.is_active else "inactive",
                    last_seen_at=device.last_seen_at,
                    detail="Registered mobile app",
                )
            )

    connections = (
        await session.execute(
            select(WorkflowConnection)
            .where(
                WorkflowConnection.owner_user_id == user_id,
                WorkflowConnection.kind.in_(AI_KINDS),
            )
            .order_by(desc(WorkflowConnection.created_at))
        )
    ).scalars().all()
    for connection in connections:
        ai.append(
            CabinetItemPublic(
                id=str(connection.id),
                name=connection.name,
                kind="ai_connection",
                status="configured" if connection.secret_box else "missing_credential",
                last_seen_at=None,
                detail=connection.kind,
            )
        )

    listings = (
        await session.execute(
            select(AIProviderListing, WorkflowConnection)
            .join(WorkflowConnection, WorkflowConnection.id == AIProviderListing.connection_id)
            .where(WorkflowConnection.owner_user_id == user_id)
            .order_by(AIProviderListing.model, AIProviderListing.id)
        )
    ).all()
    for listing, connection in listings:
        ai.append(
            CabinetItemPublic(
                id=str(listing.id),
                name=listing.model,
                kind="marketplace_model",
                status=listing.status,
                last_seen_at=listing.checked_at,
                detail=connection.name,
            )
        )

    return CabinetConnectionsPublic(
        devices=devices,
        ai=ai,
        empty=not devices and not ai,
        accounting_rate="1 EUR = 100 ACP",
        notes=list(NOTES),
    )
