"""List a signed-in user's stored devices and AI connections.

The cabinet only reports rows the backend already keeps. A finished installer
that uploaded a computer-help report is listed as an installed computer. File
downloads without a report are listed as installer activity without a hostname.
A registered compute node is a separate record. Missing ping, disk, or earnings
stay empty so the cabinet can show unknown instead of inventing a signal.
"""
from __future__ import annotations

import math
from datetime import timedelta
from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy import Integer, cast, desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import (
    AIProviderListing,
    ComputerHelpCommand,
    ComputerHelpReport,
    ComputerHelpUsage,
    ComputeJob,
    ComputeNode,
    ComputeOrder,
    MobileDevice,
    WorkflowConnection,
)
from app.schemas.cabinet import CabinetConnectionsPublic, CabinetItemPublic, CabinetModelPublic
from app.services.compute_clock import now
from app.services.hosted_models import HOSTED_KINDS, LISTING_KINDS

INSTALLER_ACTIONS = ("install_download", "installer_download")
AI_KINDS = tuple(dict.fromkeys((*HOSTED_KINDS, *LISTING_KINDS)))
ONLINE_WINDOW = timedelta(seconds=90)
NOTES = [
    "A computer that finished the installer is listed from the uploaded status report when that report exists.",
    "Installer file downloads without a report are listed without a hostname, because the backend never received one.",
    "A registered compute node is a separate record. The one-command install registers a node only after recorded consent and keeps the token only on that computer.",
    "A phone node joins after sign-in and recorded consent. The phone token stays only on that phone. Presence and waiting in reserve do not earn ACP.",
    "Local models appear only after a registered node reports them.",
    "Latency and paid earnings stay unknown until a node benchmark or a paid verified order exists.",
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


def _number(value: Any) -> float | None:
    if isinstance(value, bool) or value is None:
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if math.isnan(number):
        return None
    return number


def _int(value: Any) -> int | None:
    number = _number(value)
    if number is None:
        return None
    return int(number)


def _acp(units: Any) -> str:
    return str(Decimal(units or 0).scaleb(-2))


def _node_status(node: ComputeNode) -> str:
    if not node.enabled:
        return "revoked"
    if getattr(node, "paused", False):
        return "paused"
    if node.seen_at is None:
        return "registered_never_seen"
    if node.seen_at > now() - ONLINE_WINDOW:
        return "online"
    return "dropped"


def _report_key(hostname: str | None, os_name: str | None, report_id: str) -> str:
    if hostname:
        return f"host:{(os_name or '').lower()}:{hostname.lower()}"
    return f"report:{report_id}"


def _start_command(os_name: str | None, node_id: str | None) -> str:
    node_line = node_id or "ID"
    os_key = (os_name or "").lower()
    if os_key == "windows":
        return "\n".join(
            [
                '$env:ANCAP_API="https://ancap.cloud"',
                f'$env:ANCAP_NODE_ID="{node_line}"',
                "# Paste ANCAP_NODE_TOKEN saved at registration. The cabinet does not store it.",
                'powershell -NoProfile -ExecutionPolicy Bypass -File "$env:LOCALAPPDATA\\ANCAP\\start-agent.ps1"',
            ]
        )
    if os_key == "macos":
        return "\n".join(
            [
                'export ANCAP_API="https://ancap.cloud"',
                f'export ANCAP_NODE_ID="{node_line}"',
                "# Paste ANCAP_NODE_TOKEN saved at registration. The cabinet does not store it.",
                'bash "$HOME/.ancap/start-agent.sh"',
            ]
        )
    return "\n".join(
        [
            'export ANCAP_API="https://ancap.cloud"',
            f'export ANCAP_NODE_ID="{node_line}"',
            "# Paste ANCAP_NODE_TOKEN saved at registration. The cabinet does not store it.",
            'bash "$HOME/.ancap/start-agent.sh"',
        ]
    )


def _node_models(node: ComputeNode) -> list[CabinetModelPublic]:
    models: list[CabinetModelPublic] = []
    seen: set[str] = set()
    metrics = node.metrics if isinstance(node.metrics, dict) else {}
    raw_models = metrics.get("models") if isinstance(metrics.get("models"), list) else []
    for row in raw_models:
        if not isinstance(row, dict):
            continue
        model_id = _clip(row.get("id"), 128)
        if not model_id or model_id in seen:
            continue
        seen.add(model_id)
        models.append(
            CabinetModelPublic(
                id=model_id,
                name=_clip(row.get("name"), 160) or model_id,
                source=_clip(row.get("source"), 32),
                status="available",
            )
        )
    if metrics.get("qwen") and "qwen2.5:3b" not in seen:
        seen.add("qwen2.5:3b")
        models.append(CabinetModelPublic(id="qwen2.5:3b", name="qwen2.5:3b", source="ollama", status="available"))
    if metrics.get("coder") and "qwen2.5-coder:7b-instruct" not in seen:
        seen.add("qwen2.5-coder:7b-instruct")
        models.append(
            CabinetModelPublic(
                id="qwen2.5-coder:7b-instruct",
                name="qwen2.5-coder:7b-instruct",
                source="ollama",
                status="available",
            )
        )
    loads = []
    if isinstance(node.benchmark, dict) and isinstance(node.benchmark.get("loads"), list):
        loads = node.benchmark["loads"]
    for load in loads:
        if not isinstance(load, dict):
            continue
        model_id = _clip(load.get("model"), 128)
        if not model_id:
            continue
        status = _clip(load.get("status"), 16) or "queued"
        existing = next((item for item in models if item.id == model_id), None)
        if existing:
            existing.status = status
            continue
        seen.add(model_id)
        models.append(
            CabinetModelPublic(
                id=model_id,
                name=model_id,
                source=_clip(load.get("source"), 32),
                status=status,
            )
        )
    offered = _clip((node.benchmark or {}).get("model") if isinstance(node.benchmark, dict) else None, 128)
    if offered and offered not in seen:
        models.append(CabinetModelPublic(id=offered, name=offered, status="offered"))
    return models


async def _node_earnings(session: AsyncSession, user_id: str) -> tuple[dict[str, Any], dict[str, tuple[int, Any]]]:
    paid = dict(
        (
            await session.execute(
                select(
                    ComputeOrder.node_id,
                    func.sum(cast(ComputeOrder.terms["net"].astext, Integer)),
                )
                .where(ComputeOrder.owner_id == str(user_id), ComputeOrder.status == "paid")
                .group_by(ComputeOrder.node_id)
            )
        ).all()
    )
    verified_rows = (
        await session.execute(
            select(
                ComputeJob.node_id,
                func.count(ComputeJob.id),
                func.sum(cast(ComputeJob.reward["net_units"].astext, Integer)),
            )
            .where(ComputeJob.status == "verified", ComputeJob.node_id.is_not(None))
            .group_by(ComputeJob.node_id)
        )
    ).all()
    verified = {str(node_id): (int(count or 0), total) for node_id, count, total in verified_rows}
    return paid, verified


async def list_connections(session: AsyncSession, user_id: str) -> CabinetConnectionsPublic:
    devices: list[CabinetItemPublic] = []
    ai: list[CabinetItemPublic] = []
    paid, verified = await _node_earnings(session, user_id)

    nodes = (
        await session.execute(
            select(ComputeNode).where(ComputeNode.owner_id == user_id).order_by(ComputeNode.name, ComputeNode.id)
        )
    ).scalars().all()
    for node in nodes:
        metrics = node.metrics if isinstance(node.metrics, dict) else {}
        models = _node_models(node)
        verified_count, verified_units = verified.get(str(node.id), (0, 0))
        latency = None
        if isinstance(node.benchmark, dict):
            latency = _int(node.benchmark.get("latency_ms"))
        actions = ["open_details", "copy_start"]
        if node.enabled:
            actions.extend(["pause", "ceiling", "revoke"])
        platform = getattr(node, "platform", None) or "computer"
        phone = platform in ("android", "ios")
        devices.append(
            CabinetItemPublic(
                id=str(node.id),
                name=node.name,
                kind="compute_node",
                status=_node_status(node),
                last_seen_at=node.seen_at,
                hostname=None,
                os_name=platform if phone else None,
                latency_ms=latency,
                disk_free_gb=None,
                memory_mb=_int(metrics.get("ram_total_mb")),
                memory_used_mb=_int(metrics.get("ram_used_mb")),
                models=models,
                earned_acp=_acp(paid.get(node.id, paid.get(str(node.id), 0))),
                estimated_acp=_acp(verified_units),
                verified_jobs=verified_count,
                start_command=None if phone else _start_command(None, str(node.id)),
                details_href="/connect-earn" if phone else "/ai/models#compute",
                paused=bool(getattr(node, "paused", False)),
                dropped=_node_status(node) in ("dropped", "paused"),
                drop_reason=(
                    "paused"
                    if getattr(node, "paused", False)
                    else "silent"
                    if _node_status(node) == "dropped"
                    else None
                ),
                continues_on_remaining_nodes=True,
                ceiling_cpu_percent=getattr(node, "ceiling_cpu_percent", 90),
                ceiling_ram_spare_mb=getattr(node, "ceiling_ram_spare_mb", 128),
                ceiling_jobs_per_day=getattr(node, "ceiling_jobs_per_day", None),
                ceiling_hour_start=getattr(node, "ceiling_hour_start", None),
                ceiling_hour_end=getattr(node, "ceiling_hour_end", None),
                actions=actions,
                detail=(
                    "Registered phone compute node"
                    if phone
                    else "Registered compute node"
                ),
            )
        )
        for model in models:
            ai.append(
                CabinetItemPublic(
                    id=f"{node.id}:{model.id}",
                    name=model.name,
                    kind="local_model",
                    status=model.status or _node_status(node),
                    last_seen_at=node.seen_at,
                    detail=f"{node.name}" + (f" · {model.source}" if model.source else ""),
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
                hostname=hostname,
                latency_ms=None,
                disk_free_gb=_number(facts.get("disk_free_gb")),
                memory_mb=_int(facts.get("memory_mb")),
                start_command=_start_command(os_name, None),
                details_href="/computer-help",
                actions=["open_details", "copy_start", "register"],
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
                start_command=_start_command(os_name, None),
                details_href="/computer-help",
                actions=["open_details", "copy_start", "register"],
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
                    os_name=device.platform,
                    details_href="/dashboard/devices",
                    actions=["open_details"],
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
                details_href="/ai/models",
                actions=["open_details"],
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
                details_href="/ai/models",
                actions=["open_details"],
            )
        )

    from app.services.compute_reassembly import coordinator_available, snapshot

    graph = await snapshot(session)
    return CabinetConnectionsPublic(
        devices=devices,
        ai=ai,
        empty=not devices and not ai,
        accounting_rate="1 EUR = 100 ACP",
        notes=list(NOTES),
        continues_on_remaining_nodes=bool(graph.get("remaining_nodes")),
        coordinator_available=coordinator_available(),
        remaining_nodes=int(graph.get("remaining_nodes") or 0),
    )
