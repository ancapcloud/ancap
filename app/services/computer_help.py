"""Paid computer and server help: setup check, confirmed cleanup, status report."""
from __future__ import annotations

import hashlib
import io
import json
import secrets
import zipfile
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

from fastapi import HTTPException, Request
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.constants import PLATFORM_ACCOUNT_OWNER_ID
from app.db.models import (
    ComputerHelpCommand,
    ComputerHelpOrder,
    ComputerHelpReport,
    ComputerHelpUsage,
    ComputeNode,
    LedgerEventTypeEnum,
)
from app.services.eur_pricing import eur_to_acp
from app.services.ledger import (
    append_event,
    balance_for_account,
    get_or_create_account,
    is_ledger_invariant_halted,
    lock_account_for_spend,
)

PRICE_EUR = Decimal("1.00")
CHARGE_ACP = Decimal("100.00")
CONFIRM_PHRASE = "YES"
SCRIPT_DIR = Path(__file__).resolve().parents[2] / "scripts" / "computer_help"
REPO_ROOT = Path(__file__).resolve().parents[2]
ALLOWED_FILES = {
    "helper.sh": "text/x-shellscript",
    "helper.ps1": "text/plain",
    "policy.json": "application/json",
    "install_client.sh": "text/x-shellscript",
    "install_client.ps1": "text/plain",
    "install-manifest.json": "application/json",
    "bundle.zip": "application/zip",
}
CLIENT_BUNDLE_FILES = (
    "app/__init__.py",
    "app/services/__init__.py",
    "app/services/compute_pilot.py",
    "scripts/__init__.py",
    "scripts/compute_agent.py",
    "scripts/compute_models.py",
    "scripts/compute_tasks.py",
    "scripts/compute_server_cpu.py",
    "scripts/requirements-compute-agent.txt",
)
INSTALL_README = """ANCAP client install

This folder was created by a personal ANCAP install command.
It contains the compute-agent files needed to connect this computer to ANCAP.

Next steps:
1. Install Python 3.12 if it is missing.
2. Install Docker only if this computer will run compute jobs.
3. Sign in at https://ancap.cloud/ai/models and register this computer.
4. Set ANCAP_NODE_ID and ANCAP_NODE_TOKEN from that page.
5. Run start-agent.sh on Linux/macOS or start-agent.ps1 on Windows.

The install does not store node tokens, wallet seeds, or other credentials.
It does not add autostart or remote control.
"""
FORBIDDEN_PATH_MARKERS = (
    "documents",
    "desktop",
    "downloads",
    ".ssh",
    ".gnupg",
    "credentials",
    "keychain",
    "password",
    "wallet",
    "token",
    "secret",
    ".pem",
    "id_rsa",
    "/etc/",
    "/usr/",
    "/bin/",
    "/sbin/",
    "/system/",
    "\\windows\\",
    "\\system32\\",
    "program files",
    "library/keychains",
)
NEEDED_COMPUTER = [
    {"id": "disk", "label": "At least 5 GB free disk space"},
    {"id": "memory", "label": "At least 2048 MB RAM"},
    {"id": "network", "label": "Working HTTPS download with curl or PowerShell"},
    {"id": "updates", "label": "Operating system updates reviewed by the owner"},
]
NEEDED_SERVER = NEEDED_COMPUTER + [
    {"id": "time", "label": "Clock roughly in sync"},
    {"id": "ssh_local", "label": "Local admin access stays with the owner; ANCAP does not take remote control"},
]


def charge_acp() -> Decimal:
    amount = eur_to_acp(PRICE_EUR)
    if amount != CHARGE_ACP:
        raise HTTPException(status_code=500, detail="Computer help price must stay 1 EUR = 100 ACP")
    return amount


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def public_api_base(request: Request) -> str:
    host = (request.headers.get("x-forwarded-host") or request.url.hostname or "").split(",")[0].strip().lower()
    if host in {"ancap.cloud", "www.ancap.cloud", "api.ancap.cloud"}:
        return "https://api.ancap.cloud/v1"
    return str(request.base_url).rstrip("/") + "/v1"


def download_sources(api_base: str) -> list[str]:
    sources = [api_base.rstrip("/")]
    for extra in ("https://api.ancap.cloud/v1", "https://ancap.cloud/api/v1"):
        if extra not in sources:
            sources.append(extra)
    return sources


def catalog() -> dict[str, Any]:
    return {
        "title": "Computer and server help",
        "summary": "Paid full ANCAP install for a computer or server, plus a setup check, safe cleanup preview, and a short status report.",
        "price_eur": "1.00",
        "charge_acp": str(charge_acp()),
        "accounting_rate": "1 EUR = 100 ACP",
        "includes": [
            "A unique install command for Windows, Linux, or macOS",
            "ANCAP client files downloaded from the ANCAP server and nodes",
            "Python virtual environment and compute-agent packages in the ANCAP folder",
            "Check of what is needed for normal operation",
            "Cleanup preview with explicit confirmation",
            "Short status report",
        ],
        "safety": [
            "The install command prints what will be installed before writing files",
            "Cleanup shows the list first and waits for YES",
            "Documents, credentials, and system files are never removed",
            "The helper runs only when the owner starts the command",
            "No remote takeover, hidden persistence, or credential harvesting",
        ],
        "commands_note": "Each paid order issues a unique command for that signed-in user so usage can be analyzed.",
        "installs": [
            "ANCAP compute-agent client files",
            "Python virtual environment in ~/.ancap or %LOCALAPPDATA%\\ANCAP",
            "Compute-agent Python packages",
            "Computer-help check, cleanup, and report helpers",
            "Start scripts that wait for the owner to paste node ID and token from the site",
        ],
    }


def needed_for(target: str) -> list[dict[str, str]]:
    return list(NEEDED_SERVER if target == "server" else NEEDED_COMPUTER)


def evaluate_check(target: str, facts: dict[str, Any] | None) -> dict[str, Any]:
    facts = facts or {}
    findings: list[dict[str, Any]] = []
    disk = facts.get("disk_free_gb")
    memory = facts.get("memory_mb")
    if disk is not None:
        ok = float(disk) >= 5
        findings.append({"id": "disk", "ok": ok, "detail": f"{disk} GB free"})
    if memory is not None:
        ok = float(memory) >= 2048
        findings.append({"id": "memory", "ok": ok, "detail": f"{memory} MB RAM"})
    if "curl" in facts or "python3" in facts:
        findings.append({
            "id": "network",
            "ok": bool(facts.get("curl") or facts.get("python3")),
            "detail": "Download tools present" if (facts.get("curl") or facts.get("python3")) else "Install curl or keep PowerShell available",
        })
    missing = [item["id"] for item in findings if not item.get("ok")]
    if not facts:
        summary = "No machine facts yet. Run the personal command to collect a live check."
    elif missing:
        summary = "Needs attention: " + ", ".join(missing)
    else:
        summary = "Basic operating checks look ready."
    return {
        "target": target,
        "needed": needed_for(target),
        "findings": findings,
        "summary": summary,
    }


def path_is_forbidden(path: str) -> bool:
    lowered = (path or "").replace("\\", "/").lower()
    return any(marker in lowered for marker in FORBIDDEN_PATH_MARKERS)


def preview_cleanup(candidates: list[dict[str, Any]] | None) -> dict[str, Any]:
    items: list[dict[str, Any]] = []
    skipped: list[dict[str, Any]] = []
    for raw in candidates or []:
        path = str(raw.get("path") or "")
        category = str(raw.get("category") or "user_temp")
        row = {"path": path, "category": category, "label": str(raw.get("label") or path)}
        if not path or path_is_forbidden(path) or category not in {"user_temp", "pip_cache", "thumbnails"}:
            skipped.append({**row, "reason": "protected or outside the cleanup allowlist"})
            continue
        items.append(row)
    preview_id = hashlib.sha256(json.dumps(items, sort_keys=True).encode("utf-8")).hexdigest()[:24]
    return {
        "preview_id": preview_id,
        "items": items,
        "skipped": skipped,
        "confirm_phrase": CONFIRM_PHRASE,
        "note": "Nothing is deleted until the owner confirms. Documents, credentials, and system files stay in place.",
    }


def confirm_cleanup(preview: dict[str, Any], *, confirm: bool, phrase: str) -> dict[str, Any]:
    if not confirm or phrase.strip() != CONFIRM_PHRASE:
        raise HTTPException(status_code=400, detail="Cleanup requires confirm=true and the phrase YES")
    return {
        "accepted": True,
        "preview_id": preview["preview_id"],
        "items": preview["items"],
        "note": "Confirmation recorded. Files are removed only by the local helper on the owner's machine.",
    }


def bundle_zip_bytes() -> bytes:
    missing = [rel for rel in CLIENT_BUNDLE_FILES if not (REPO_ROOT / rel).is_file()]
    if missing:
        raise HTTPException(status_code=500, detail="ANCAP client bundle is incomplete")
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for rel in CLIENT_BUNDLE_FILES:
            archive.write(REPO_ROOT / rel, rel)
        archive.write(REPO_ROOT / "scripts" / "requirements-compute-agent.txt", "requirements-compute-agent.txt")
        archive.writestr("README.txt", INSTALL_README)
    return buf.getvalue()


def file_bytes(name: str) -> tuple[bytes, str]:
    if name not in ALLOWED_FILES:
        raise HTTPException(status_code=404, detail="Unknown helper file")
    if name == "bundle.zip":
        return bundle_zip_bytes(), ALLOWED_FILES[name]
    path = SCRIPT_DIR / name
    if not path.is_file():
        raise HTTPException(status_code=404, detail="Helper file is missing")
    return path.read_bytes(), ALLOWED_FILES[name]


def build_commands(api_base: str, command_code: str, token: str) -> dict[str, str]:
    query = f"code={command_code}&token={token}"
    windows = (
        "powershell -NoProfile -ExecutionPolicy Bypass -Command "
        f"\"irm '{api_base}/computer-help/install/windows?{query}' | iex\""
    )
    linux = f"curl -fsSL '{api_base}/computer-help/install/linux?{query}' | bash"
    macos = f"curl -fsSL '{api_base}/computer-help/install/macos?{query}' | bash"
    return {"command_code": command_code, "windows": windows, "linux": linux, "macos": macos}


def install_script(os_name: str, api_base: str, command_code: str, token: str, sources: list[str]) -> str:
    source_list = " ".join(sources)
    if os_name == "windows":
        return f"""$ErrorActionPreference = 'Stop'
$Code = '{command_code}'
$Token = '{token}'
$Api = '{api_base}'
$Sources = @({", ".join("'" + s + "'" for s in sources)})
Write-Host 'ANCAP full install for Windows'
Write-Host 'This command downloads ANCAP client files from the ANCAP server and nodes.'
Write-Host 'Destination: %LOCALAPPDATA%\\ANCAP'
Write-Host 'Will install: compute-agent files, a Python virtual environment, compute-agent packages, and computer-help helpers.'
Write-Host 'Will not: harvest credentials, add autostart, or enable remote control.'
$Work = Join-Path $env:TEMP ("ancap-install-" + $Code)
New-Item -ItemType Directory -Force -Path $Work | Out-Null
function Get-AncapFile([string]$Name, [string]$OutFile) {{
  foreach ($Src in $Sources) {{
    try {{
      Invoke-WebRequest -UseBasicParsing -Uri ($Src.TrimEnd('/') + '/computer-help/files/' + $Name + '?code=' + $Code + '&token=' + $Token) -OutFile $OutFile
      return
    }} catch {{ }}
  }}
  throw "Could not download $Name from the ANCAP server or nodes."
}}
Get-AncapFile 'install_client.ps1' (Join-Path $Work 'install_client.ps1')
& (Join-Path $Work 'install_client.ps1') -Api $Api -Code $Code -Token $Token -Sources $Sources
"""
    return f"""#!/usr/bin/env bash
set -euo pipefail
CODE='{command_code}'
TOKEN='{token}'
API='{api_base}'
SOURCES="{source_list}"
OS_NAME='{os_name}'
echo "ANCAP full install for $OS_NAME"
echo "This command downloads ANCAP client files from the ANCAP server and nodes."
echo "Destination: $HOME/.ancap"
echo "Will install: compute-agent files, a Python virtual environment, compute-agent packages, and computer-help helpers."
echo "Will not: harvest credentials, add autostart, or enable remote control."
WORKDIR="${{TMPDIR:-/tmp}}/ancap-install-$CODE"
mkdir -p "$WORKDIR"
download() {{
  local name="$1"
  local dest="$2"
  local src
  for src in $SOURCES; do
    if curl -fsSL "$src/computer-help/files/$name?code=$CODE&token=$TOKEN" -o "$dest"; then
      return 0
    fi
  done
  echo "Could not download $name from the ANCAP server or nodes." >&2
  exit 1
}}
download install_client.sh "$WORKDIR/install_client.sh"
chmod +x "$WORKDIR/install_client.sh"
bash "$WORKDIR/install_client.sh" --api "$API" --code "$CODE" --token "$TOKEN" --sources "$SOURCES" --os "$OS_NAME" "$@"
"""


async def record_usage(
    session: AsyncSession,
    *,
    user_id: str,
    action: str,
    source: str,
    command: ComputerHelpCommand | None = None,
    order_id: str | None = None,
    os_name: str | None = None,
    details: dict[str, Any] | None = None,
) -> ComputerHelpUsage:
    row = ComputerHelpUsage(
        id=uuid4(),
        user_id=user_id,
        command_id=str(command.id) if command is not None else None,
        order_id=order_id or (str(command.order_id) if command is not None else None),
        action=action,
        os_name=os_name,
        source=source,
        details=details or {},
        created_at=datetime.now(UTC),
    )
    session.add(row)
    if command is not None:
        command.last_used_at = datetime.now(UTC)
    await session.flush()
    return row


async def resolve_command(session: AsyncSession, *, code: str, token: str) -> ComputerHelpCommand:
    if not code or not token:
        raise HTTPException(status_code=401, detail="Computer help command token required")
    row = (
        await session.execute(select(ComputerHelpCommand).where(ComputerHelpCommand.command_code == code))
    ).scalar_one_or_none()
    if row is None or row.token_hash != hash_token(token):
        raise HTTPException(status_code=401, detail="Invalid computer help command")
    return row


async def latest_paid_order(session: AsyncSession, user_id: str) -> ComputerHelpOrder | None:
    return (
        await session.execute(
            select(ComputerHelpOrder)
            .where(ComputerHelpOrder.user_id == user_id, ComputerHelpOrder.status == "paid")
            .order_by(desc(ComputerHelpOrder.paid_at))
            .limit(1)
        )
    ).scalar_one_or_none()


async def command_for_order(session: AsyncSession, order_id: str) -> ComputerHelpCommand | None:
    return (
        await session.execute(select(ComputerHelpCommand).where(ComputerHelpCommand.order_id == order_id))
    ).scalar_one_or_none()


def order_public(order: ComputerHelpOrder, command: ComputerHelpCommand, api_base: str) -> dict[str, Any]:
    return {
        "id": str(order.id),
        "status": order.status,
        "target": order.target,
        "price_eur": str(order.price_eur),
        "charge_acp": str(order.charge_acp),
        "paid_at": order.paid_at,
        "commands": build_commands(api_base, command.command_code, command.run_token),
    }


async def place_paid_order(
    session: AsyncSession,
    *,
    user_id: str,
    target: str,
    confirm_charge: bool,
    api_base: str,
) -> dict[str, Any]:
    if not confirm_charge:
        raise HTTPException(status_code=400, detail="confirm_charge must be true after the user confirms 1 EUR / 100 ACP")
    if target not in {"computer", "server"}:
        raise HTTPException(status_code=400, detail="target must be computer or server")
    if await is_ledger_invariant_halted(session):
        raise HTTPException(status_code=503, detail="Ledger invariant violated; operations temporarily blocked")

    amount = charge_acp()
    user_uuid = UUID(str(user_id))
    payer = await get_or_create_account(session, "user", user_uuid)
    await lock_account_for_spend(session, payer.id)
    platform = await get_or_create_account(session, "system", PLATFORM_ACCOUNT_OWNER_ID)
    available = (await balance_for_account(session, payer.id, "ACP")).get("ACP") or Decimal("0")
    if available < amount:
        raise HTTPException(
            status_code=402,
            detail={
                "message": "Insufficient ACP for computer help",
                "required": str(amount),
                "available": str(available),
                "price_eur": "1.00",
            },
        )

    event = await append_event(
        session,
        LedgerEventTypeEnum.fee,
        "ACP",
        amount,
        src_account_id=payer.id,
        dst_account_id=platform.id,
        metadata={
            "type": "computer_help_order",
            "user_id": str(user_id),
            "target": target,
            "price_eur": "1.00",
        },
    )
    now = datetime.now(UTC)
    order = ComputerHelpOrder(
        id=uuid4(),
        user_id=user_id,
        target=target,
        status="paid",
        price_eur=PRICE_EUR,
        charge_acp=amount,
        ledger_event_id=str(event.id),
        created_at=now,
        paid_at=now,
    )
    session.add(order)
    await session.flush()

    token = "chh_" + secrets.token_urlsafe(24)
    command = ComputerHelpCommand(
        id=uuid4(),
        user_id=user_id,
        order_id=str(order.id),
        command_code="ch_" + secrets.token_hex(12),
        token_hash=hash_token(token),
        run_token=token,
        created_at=now,
    )
    session.add(command)
    await session.flush()
    await record_usage(
        session,
        user_id=user_id,
        action="order_paid",
        source="site",
        command=command,
        order_id=str(order.id),
        details={"price_eur": "1.00", "charge_acp": str(amount), "target": target},
    )
    return order_public(order, command, api_base)


async def node_labels(session: AsyncSession) -> list[str]:
    rows = (
        await session.execute(select(ComputeNode.id, ComputeNode.name).where(ComputeNode.enabled.is_(True)).limit(20))
    ).all()
    return [f"{name}:{node_id}" for node_id, name in rows]


async def manifest_for(session: AsyncSession, command: ComputerHelpCommand, api_base: str) -> dict[str, Any]:
    sources = download_sources(api_base)
    nodes = await node_labels(session)
    files = [
        {"name": name, "url": f"{api_base}/computer-help/files/{name}?code={command.command_code}"}
        for name in ALLOWED_FILES
    ]
    return {
        "command_code": command.command_code,
        "files": files,
        "sources": sources,
        "nodes": nodes,
    }


def report_public(row: ComputerHelpReport) -> dict[str, Any]:
    payload = row.payload or {}
    summary = str(payload.get("summary") or payload.get("check", {}).get("summary") or "Status report saved")
    return {
        "id": str(row.id),
        "target": row.target,
        "os_name": row.os_name,
        "summary": summary,
        "payload": payload,
        "created_at": row.created_at,
    }


async def save_report(
    session: AsyncSession,
    *,
    user_id: str,
    target: str,
    os_name: str | None,
    facts: dict[str, Any],
    check: dict[str, Any],
    cleanup: dict[str, Any],
    command: ComputerHelpCommand | None,
    source: str,
) -> ComputerHelpReport:
    evaluated = evaluate_check(target, facts)
    payload = {
        "facts": facts,
        "check": {**evaluated, **(check or {})},
        "cleanup": cleanup or {},
        "summary": evaluated["summary"],
        "safety": catalog()["safety"],
    }
    row = ComputerHelpReport(
        id=uuid4(),
        user_id=user_id,
        command_id=str(command.id) if command is not None else None,
        order_id=str(command.order_id) if command is not None else None,
        target=target,
        os_name=os_name,
        payload=payload,
        created_at=datetime.now(UTC),
    )
    session.add(row)
    await session.flush()
    await record_usage(
        session,
        user_id=user_id,
        action="report_submitted",
        source=source,
        command=command,
        os_name=os_name,
        details={"report_id": str(row.id), "summary": evaluated["summary"]},
    )
    return row


async def require_paid_user(session: AsyncSession, user_id: str) -> ComputerHelpOrder:
    order = await latest_paid_order(session, user_id)
    if order is None:
        raise HTTPException(status_code=402, detail="Pay 1 EUR / 100 ACP before using computer help")
    return order
