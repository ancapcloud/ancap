"""Free computer and server help: setup check, confirmed cleanup, status report."""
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
from uuid import uuid4

from fastapi import HTTPException, Request
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.db.models import (
    ComputerHelpCommand,
    ComputerHelpOrder,
    ComputerHelpReport,
    ComputerHelpUsage,
    ComputeNode,
)

PRICE_EUR = Decimal("0.00")
CHARGE_ACP = Decimal("0.00")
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
    "checksums.json": "application/json",
}
CHECKSUM_FILES = (
    "bundle.zip",
    "helper.sh",
    "helper.ps1",
    "policy.json",
    "install-manifest.json",
    "install_client.sh",
    "install_client.ps1",
)
CLIENT_BUNDLE_FILES = (
    "app/__init__.py",
    "app/services/__init__.py",
    "app/services/compute_pilot.py",
    "app/services/compute_model_shard.py",
    "scripts/__init__.py",
    "scripts/compute_agent.py",
    "scripts/compute_shard.py",
    "scripts/compute_models.py",
    "scripts/compute_tasks.py",
    "scripts/compute_server_cpu.py",
    "scripts/requirements-compute-agent.txt",
)
INSTALL_README = """ANCAP client install

This folder was created by a personal ANCAP install command.
It contains the compute-agent files needed to connect this computer to ANCAP.

The install command installs Python, Docker, and Ollama when they are missing,
downloads these files, creates the Python environment, installs compute-agent
packages, and pulls python:3.12-slim. A compute node is registered only after
the owner records consent. The node token is stored only in this folder and is
not printed. After the agent starts, the window can be closed.

Paid compute orders stay behind FF_COMPUTE_ORDERS. This install does not
invent payouts. Wallet seeds and other credentials are not collected.
Remote control is not added.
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
    return CHARGE_ACP


def earning_status() -> dict[str, Any]:
    settings = get_settings()
    compute_orders = bool(settings.ff_compute_orders)
    ai_paid_calls = bool(settings.ff_ai_paid_calls)
    blockers: list[str] = []
    if not compute_orders:
        blockers.append(
            "Paid compute orders are off because FF_COMPUTE_ORDERS is false. "
            "The owner can still register the computer and run the public sample, "
            "but the node cannot take paid marketplace work until that flag is on."
        )
    if not ai_paid_calls:
        blockers.append(
            "Paid AI workflow calls are off because FF_AI_PAID_CALLS is false. "
            "That flag is separate from compute-node earning and was left unchanged."
        )
    return {
        "connect_path": "/computer-help",
        "register_endpoint": "/v1/compute/nodes",
        "consent_required": True,
        "consent_endpoint": "/v1/compute/node-consent",
        "terms_url": "/legal/terms",
        "ff_compute_orders": compute_orders,
        "ff_ai_paid_calls": ai_paid_calls,
        "node_registration_available": True,
        "paid_compute_orders_available": compute_orders,
        "blockers": blockers,
        "note": (
            "Paste one command to install missing parts. A node joins only after "
            "the owner records consent to the terms of use and node reward terms. "
            "Silence and installing the agent alone are not consent. The node "
            "token stays only on that computer. This page does not invent payouts. "
            "Earnings appear only after the existing compute marketplace records "
            "verified work."
        ),
    }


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
        "summary": "Free full ANCAP install for a computer or server, plus a setup check, safe cleanup preview, a short status report, and the recorded-consent path to connect unused capacity.",
        "free": True,
        "price_eur": "0.00",
        "charge_acp": str(charge_acp()),
        "accounting_rate": "1 EUR = 100 ACP",
        "includes": [
            "One unique install command for Windows, Linux, or macOS",
            "ANCAP client files downloaded from the ANCAP server and nodes",
            "Python, Docker, and Ollama when they are missing",
            "Python virtual environment and compute-agent packages in the ANCAP folder",
            "Docker image python:3.12-slim",
            "Compute-node registration only after recorded consent, with the token kept only on this computer",
            "Agent start as a user service or background process so the window can be closed",
            "Check of what is needed for normal operation",
            "Cleanup preview with explicit confirmation",
            "Short status report",
        ],
        "safety": [
            "The install command and installer file print what will be installed before writing files",
            "Downloaded files are checked with SHA-256 before install",
            "Cleanup shows the list first and waits for YES",
            "Documents, credentials, and system files are never removed",
            "The helper runs only when the owner starts the command",
            "No remote takeover or credential harvesting",
            "A node is registered only after recorded consent. Silence and installing the agent alone are not consent",
            "The owner-started command keeps the agent running as a visible user service or background process",
        ],
        "commands_note": "Each signed-in user receives one unique command so usage can be analyzed. Paste it once. Computer help itself is free.",
        "earn": earning_status(),
        "installs": [
            "Python 3.12 when Python 3 is missing",
            "Docker when Docker is missing",
            "Ollama when Ollama is missing",
            "ANCAP compute-agent client files",
            "Python virtual environment in ~/.ancap or %LOCALAPPDATA%\\ANCAP",
            "Compute-agent Python packages",
            "python:3.12-slim",
            "Compute-node registration after recorded consent",
            "Computer-help check, cleanup, and report helpers",
            "Agent start using the local node token, kept running after the window is closed",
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


def _zip_bytes(name: str, payload: bytes) -> tuple[zipfile.ZipInfo, bytes]:
    info = zipfile.ZipInfo(filename=name, date_time=(2026, 1, 1, 0, 0, 0))
    info.compress_type = zipfile.ZIP_DEFLATED
    return info, payload


def bundle_zip_bytes() -> bytes:
    missing = [rel for rel in CLIENT_BUNDLE_FILES if not (REPO_ROOT / rel).is_file()]
    if missing:
        raise HTTPException(status_code=500, detail="ANCAP client bundle is incomplete")
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for rel in CLIENT_BUNDLE_FILES:
            info, payload = _zip_bytes(rel, (REPO_ROOT / rel).read_bytes())
            archive.writestr(info, payload)
        req = (REPO_ROOT / "scripts" / "requirements-compute-agent.txt").read_bytes()
        info, payload = _zip_bytes("requirements-compute-agent.txt", req)
        archive.writestr(info, payload)
        info, payload = _zip_bytes("README.txt", INSTALL_README.encode("utf-8"))
        archive.writestr(info, payload)
    return buf.getvalue()


def checksums_payload() -> dict[str, Any]:
    files = {}
    for name in CHECKSUM_FILES:
        payload, _media = file_bytes(name)
        files[name] = hashlib.sha256(payload).hexdigest()
    return {"algorithm": "sha256", "files": files}


def file_bytes(name: str) -> tuple[bytes, str]:
    if name not in ALLOWED_FILES:
        raise HTTPException(status_code=404, detail="Unknown helper file")
    if name == "bundle.zip":
        return bundle_zip_bytes(), ALLOWED_FILES[name]
    if name == "checksums.json":
        return json.dumps(checksums_payload(), indent=2, sort_keys=True).encode("utf-8") + b"\n", ALLOWED_FILES[name]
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
Write-Host 'Will install: Python, Docker, and Ollama if missing, compute-agent files, a Python virtual environment, compute-agent packages, and computer-help helpers.'
Write-Host 'Will also: pull python:3.12-slim, register this computer only after recorded consent, and start the agent in the background.'
Write-Host 'Will not: harvest credentials, enable remote control, print the node token, or register without recorded consent.'
Write-Host 'You can close this window after the agent starts.'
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
echo "Will install: Python, Docker, and Ollama if missing, compute-agent files, a Python virtual environment, compute-agent packages, and computer-help helpers."
echo "Will also: pull python:3.12-slim, register this computer only after recorded consent, and start the agent in the background."
echo "Will not: harvest credentials, enable remote control, print the node token, or register without recorded consent."
echo "You can close this window after the agent starts."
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


async def latest_access_order(session: AsyncSession, user_id: str) -> ComputerHelpOrder | None:
    return (
        await session.execute(
            select(ComputerHelpOrder)
            .where(
                ComputerHelpOrder.user_id == user_id,
                ComputerHelpOrder.status.in_(("active", "paid")),
            )
            .order_by(desc(ComputerHelpOrder.created_at))
            .limit(1)
        )
    ).scalar_one_or_none()


async def command_for_order(session: AsyncSession, order_id: str) -> ComputerHelpCommand | None:
    return (
        await session.execute(select(ComputerHelpCommand).where(ComputerHelpCommand.order_id == order_id))
    ).scalar_one_or_none()


def installer_filename(os_name: str, command_code: str) -> str:
    if os_name == "windows":
        return f"ancap-install-{command_code}.ps1"
    return f"ancap-install-{command_code}-{os_name}.sh"


def installer_run_hint(os_name: str, filename: str) -> str:
    if os_name == "windows":
        return f'powershell -NoProfile -ExecutionPolicy Bypass -File .\\{filename}'
    return f"bash {filename}"


def build_installers(api_base: str, command_code: str, token: str) -> dict[str, Any]:
    query = f"code={command_code}&token={token}"
    installers: dict[str, Any] = {"command_code": command_code}
    for os_name in ("windows", "linux", "macos"):
        filename = installer_filename(os_name, command_code)
        installers[os_name] = {
            "filename": filename,
            "download_url": f"{api_base}/computer-help/installer/{os_name}?{query}",
            "run": installer_run_hint(os_name, filename),
        }
    return installers


def installer_file(os_name: str, api_base: str, command_code: str, token: str, sources: list[str]) -> str:
    source_list = " ".join(sources)
    filename = installer_filename(os_name, command_code)
    if os_name == "windows":
        body = (SCRIPT_DIR / "install_client.ps1").read_text(encoding="utf-8")
        header = (
            f"# {filename}\n"
            f"# Unique ANCAP installer for command {command_code}.\n"
            "# Download this file from the ANCAP site, then run it yourself.\n"
        )
        # PowerShell requires param() before other statements. Keep comments first,
        # then rewrite the param defaults so the downloaded file is self-contained.
        rewritten = body.replace(
            '[string]$Api = $(if ($env:ANCAP_INSTALL_API) { $env:ANCAP_INSTALL_API } else { "" }),',
            f"[string]$Api = '{api_base}',",
        ).replace(
            '[string]$Code = $(if ($env:ANCAP_INSTALL_CODE) { $env:ANCAP_INSTALL_CODE } else { "" }),',
            f"[string]$Code = '{command_code}',",
        ).replace(
            '[string]$Token = $(if ($env:ANCAP_INSTALL_TOKEN) { $env:ANCAP_INSTALL_TOKEN } else { "" }),',
            f"[string]$Token = '{token}',",
        ).replace(
            "[string[]]$Sources = @(),",
            "[string[]]$Sources = @(" + ", ".join("'" + s + "'" for s in sources) + "),",
        )
        return header + rewritten
    body = (SCRIPT_DIR / "install_client.sh").read_text(encoding="utf-8")
    if body.startswith("#!"):
        body = body.split("\n", 1)[1]
    return (
        "#!/usr/bin/env bash\n"
        f"# {filename}\n"
        f"# Unique ANCAP installer for command {command_code}.\n"
        "# Download this file from the ANCAP site, then run it yourself.\n"
        f"export ANCAP_INSTALL_API='{api_base}'\n"
        f"export ANCAP_INSTALL_CODE='{command_code}'\n"
        f"export ANCAP_INSTALL_TOKEN='{token}'\n"
        f"export ANCAP_INSTALL_SOURCES='{source_list}'\n"
        f"export ANCAP_INSTALL_OS='{os_name}'\n"
        + body
    )


def order_public(order: ComputerHelpOrder, command: ComputerHelpCommand, api_base: str) -> dict[str, Any]:
    return {
        "id": str(order.id),
        "status": order.status,
        "target": order.target,
        "price_eur": str(order.price_eur),
        "charge_acp": str(order.charge_acp),
        "paid_at": order.paid_at,
        "commands": build_commands(api_base, command.command_code, command.run_token),
        "installers": build_installers(api_base, command.command_code, command.run_token),
    }


async def issue_access(
    session: AsyncSession,
    *,
    user_id: str,
    target: str,
    api_base: str,
) -> dict[str, Any]:
    if target not in {"computer", "server"}:
        raise HTTPException(status_code=400, detail="target must be computer or server")

    existing = await latest_access_order(session, user_id)
    if existing is not None:
        command = await command_for_order(session, str(existing.id))
        if command is None:
            raise HTTPException(status_code=404, detail="Installer command is missing")
        return order_public(existing, command, api_base)

    now = datetime.now(UTC)
    order = ComputerHelpOrder(
        id=uuid4(),
        user_id=user_id,
        target=target,
        status="active",
        price_eur=PRICE_EUR,
        charge_acp=CHARGE_ACP,
        ledger_event_id=None,
        created_at=now,
        paid_at=None,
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
        action="access_issued",
        source="site",
        command=command,
        order_id=str(order.id),
        details={"price_eur": "0.00", "charge_acp": "0.00", "target": target, "free": True},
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


async def register_node_for_command(
    session: AsyncSession,
    command: ComputerHelpCommand,
    name: str,
) -> dict[str, str]:
    from app.services import compute_consent
    from app.services import compute_queue as queue

    await compute_consent.require_active(session, str(command.user_id))
    cleaned = (name or "").strip()[:64] or "ancap-computer"
    registered = await queue.register(session, str(command.user_id), cleaned)
    await record_usage(
        session,
        user_id=str(command.user_id),
        action="node_registered",
        source="command",
        command=command,
        details={"node_id": str(registered["id"]), "name": cleaned},
    )
    return {"id": str(registered["id"]), "token": str(registered["token"])}


async def require_access(session: AsyncSession, user_id: str, *, api_base: str = "") -> ComputerHelpOrder:
    order = await latest_access_order(session, user_id)
    if order is not None:
        return order
    issued = await issue_access(session, user_id=user_id, target="computer", api_base=api_base)
    order = await latest_access_order(session, user_id)
    if order is None:
        raise HTTPException(status_code=500, detail="Computer help access could not be issued")
    _ = issued
    return order
