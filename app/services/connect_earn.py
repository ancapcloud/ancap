"""Public connect-earn readout and one-command node setup.

The page shows only recorded ACP. Setup registers a node after recorded consent
and stores the node token only on the owner's computer.
"""

from __future__ import annotations

import hashlib
import secrets
from decimal import Decimal
from typing import Any

from fastapi import HTTPException, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import ComputeNodeSetup
from app.services import compute_consent
from app.services import compute_queue as queue
from app.services import workflow_market as market
from app.services.computer_help import bundle_zip_bytes, download_sources, public_api_base
from app.services.compute_clock import now

SETUP_FILES = ("bundle.zip", "checksums.json")


def agent_api_origin(api_base: str) -> str:
    """Origin stored as ANCAP_API. Download and join URLs keep their /v1 suffix."""
    base = str(api_base or "").strip().rstrip("/")
    if base.endswith("/v1"):
        base = base[: -len("/v1")].rstrip("/")
    if not base:
        raise HTTPException(status_code=500, detail="ANCAP API origin is missing")
    return base


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def catalog() -> dict[str, Any]:
    return {
        "title": "Connect and earn",
        "accounting_rate": "1 EUR = 100 ACP",
        "eur_acp_rate": 100,
        "compute_owner_percent": 95,
        "compute_fee_percent": 5,
        "public_chat_free": True,
        "computer_help_free": True,
        "computer_help_price_eur": "0.00",
        "computer_help_charge_acp": "0.00",
        "presence_pays_acp": False,
        "reserve_wait_pays_acp": False,
        "income_guaranteed": False,
        "consent_required": True,
        "terms_url": "/legal/terms",
        "reward_terms_url": "/legal/terms",
        "setup_path": "/connect-earn",
        "recorded_earnings_only": True,
    }


def _checksums() -> dict[str, Any]:
    payload = bundle_zip_bytes()
    return {
        "algorithm": "sha256",
        "files": {"bundle.zip": hashlib.sha256(payload).hexdigest()},
    }


def file_bytes(name: str) -> tuple[bytes, str]:
    if name == "bundle.zip":
        return bundle_zip_bytes(), "application/zip"
    if name == "checksums.json":
        import json

        return (
            json.dumps(_checksums(), indent=2, sort_keys=True).encode("utf-8") + b"\n",
            "application/json",
        )
    raise HTTPException(status_code=404, detail="Unknown setup file")


def build_commands(api_base: str, setup_code: str, token: str) -> dict[str, str]:
    query = f"code={setup_code}&token={token}"
    windows = (
        "powershell -NoProfile -ExecutionPolicy Bypass -Command "
        f"\"irm '{api_base}/connect-earn/install/windows?{query}' | iex\""
    )
    linux = f"curl -fsSL '{api_base}/connect-earn/install/linux?{query}' | bash"
    macos = f"curl -fsSL '{api_base}/connect-earn/install/macos?{query}' | bash"
    return {
        "setup_code": setup_code,
        "windows": windows,
        "linux": linux,
        "macos": macos,
    }


def owner_node(row: dict[str, Any]) -> dict[str, Any]:
    earned = Decimal(str(row.get("earned_acp") or 0)).quantize(Decimal("0.00"))
    return {
        "id": row["id"],
        "name": row["name"],
        "platform": row.get("platform") or "computer",
        "enabled": row["enabled"],
        "paused": bool(row.get("paused")),
        "online": bool(row.get("online")),
        "ceiling_cpu_percent": row.get("ceiling_cpu_percent") or 90,
        "ceiling_ram_spare_mb": row.get("ceiling_ram_spare_mb") or 128,
        "ceiling_jobs_per_day": row.get("ceiling_jobs_per_day"),
        "ceiling_jobs_remaining": row.get("ceiling_jobs_remaining"),
        "ceiling_hour_start": row.get("ceiling_hour_start"),
        "ceiling_hour_end": row.get("ceiling_hour_end"),
        "earned_acp": earned,
    }


async def owner_view(session: AsyncSession, user: str, api_base: str) -> dict[str, Any]:
    consent = compute_consent.view(await compute_consent.current(session, user))
    recorded = await market.earnings(session, user)
    nodes = [owner_node(row) for row in await queue.nodes(session, user)]
    node_total = sum((row["earned_acp"] for row in nodes), Decimal("0.00"))
    commands = None
    if consent["accepted"]:
        setup = await ensure_setup(session, user)
        commands = build_commands(api_base, setup.setup_code, setup.run_token)
    return {
        "consent_accepted": consent["accepted"],
        "terms_url": "/legal/terms",
        "recorded_total_acp": Decimal(str(recorded.get("total_acp") or 0)),
        "recorded_node_acp": node_total,
        "recorded_lines": recorded.get("lines") or [],
        "nodes": nodes,
        "commands": commands,
        "token_hidden": True,
        "income_guaranteed": False,
        "presence_pays_acp": False,
        "reserve_wait_pays_acp": False,
    }


async def current_setup(session: AsyncSession, owner_id: str) -> ComputeNodeSetup | None:
    return await session.scalar(
        select(ComputeNodeSetup).where(ComputeNodeSetup.owner_id == str(owner_id))
    )


async def ensure_setup(session: AsyncSession, owner_id: str) -> ComputeNodeSetup:
    await compute_consent.require_active(session, owner_id)
    row = await current_setup(session, owner_id)
    if row is not None and row.used_at is None:
        return row
    token = secrets.token_urlsafe(32)
    code = secrets.token_hex(8)
    stamp = now()
    if row is None:
        row = ComputeNodeSetup(
            owner_id=str(owner_id),
            setup_code=code,
            token_hash=hash_token(token),
            run_token=token,
            created_at=stamp,
            used_at=None,
            node_id=None,
        )
        session.add(row)
    else:
        row.setup_code = code
        row.token_hash = hash_token(token)
        row.run_token = token
        row.created_at = stamp
        row.used_at = None
        row.node_id = None
    await session.flush()
    return row


async def resolve_setup(session: AsyncSession, code: str, token: str) -> ComputeNodeSetup:
    if not code or not token:
        raise HTTPException(status_code=401, detail="Setup command token required")
    row = await session.scalar(
        select(ComputeNodeSetup).where(ComputeNodeSetup.setup_code == code)
    )
    if row is None or row.token_hash != hash_token(token):
        raise HTTPException(status_code=401, detail="Setup command token required")
    return row


async def join_with_setup(
    session: AsyncSession, setup: ComputeNodeSetup, name: str
) -> dict[str, str]:
    if setup.used_at is not None:
        raise HTTPException(status_code=409, detail="This setup command was already used")
    await compute_consent.require_active(session, setup.owner_id)
    created = await queue.register(session, setup.owner_id, name)
    setup.used_at = now()
    setup.node_id = created["id"]
    await session.flush()
    return created


def install_script(
    os_name: str, api_base: str, setup_code: str, token: str, sources: list[str]
) -> str:
    agent_api = agent_api_origin(api_base)
    if os_name == "windows":
        return _windows_script(agent_api, setup_code, token, sources)
    return _unix_script(os_name, agent_api, setup_code, token, sources)


_UNIX_INSTALL = """#!/usr/bin/env bash
# ANCAP one-command node setup for __OS_NAME__. Owner-started. Token stays on this computer.
set -euo pipefail
API='__API_BASE__'
CODE='__SETUP_CODE__'
TOKEN='__SETUP_TOKEN__'
SOURCES='__SOURCES__'
OS_NAME='__OS_NAME__'
DEST="${HOME}/.ancap"
fail() { echo "ANCAP setup failed: $*" >&2; exit 1; }
echo "ANCAP one-command setup for ${OS_NAME}"
echo "This command installs the ANCAP agent, registers this node after recorded consent,"
echo "and stores the node token only in ${DEST}/node.env. The token is not printed."
echo "Will not: copy the agent, scan the local network, change personal files, or download a new model."

have() { command -v "$1" >/dev/null 2>&1; }
try_install() {
  if have apt-get; then sudo apt-get update && sudo apt-get install -y "$@"; return; fi
  if have dnf; then sudo dnf install -y "$@"; return; fi
  if have pacman; then sudo pacman -Sy --noconfirm "$@"; return; fi
  if have brew; then brew install "$@"; return; fi
  return 1
}

if ! have python3.12 && ! have python3; then
  echo "Python 3 is missing. Trying to install Python 3."
  try_install python3 python3-venv python3-pip || fail "Python 3 is required. The system refused the install."
fi
PYTHON="python3"
have python3.12 && PYTHON="python3.12"
have curl || fail "curl is required."
if ! have docker; then
  echo "Docker is missing. Trying to install Docker for compute jobs."
  try_install docker.io || try_install docker || echo "Docker was not installed. Isolated compute jobs still need Docker."
fi
if have docker && ! docker info >/dev/null 2>&1; then
  sudo service docker start >/dev/null 2>&1 || sudo systemctl start docker >/dev/null 2>&1 || true
fi

WORKDIR="$(mktemp -d "${TMPDIR:-/tmp}/ancap-setup-${CODE}.XXXXXX")"
cleanup() { rm -rf "$WORKDIR"; }
trap cleanup EXIT
download() {
  local name="$1" dest="$2" src
  for src in $SOURCES; do
    if curl -fsSL "$src/connect-earn/files/$name?code=$CODE&token=$TOKEN" -o "$dest"; then
      return 0
    fi
  done
  fail "Could not download $name"
}
download checksums.json "$WORKDIR/checksums.json"
download bundle.zip "$WORKDIR/bundle.zip"
"$PYTHON" - "$WORKDIR" <<'PY'
import hashlib, json, sys
from pathlib import Path
work = Path(sys.argv[1])
payload = json.loads((work / "checksums.json").read_text(encoding="utf-8"))
expected = str((payload.get("files") or {}).get("bundle.zip") or "")
digest = hashlib.sha256((work / "bundle.zip").read_bytes()).hexdigest()
if payload.get("algorithm") != "sha256" or digest != expected:
    raise SystemExit("Checksum mismatch for bundle.zip")
print("Verified bundle.zip")
PY
mkdir -p "$DEST"
"$PYTHON" - "$WORKDIR/bundle.zip" "$DEST" <<'PY'
import sys, zipfile
from pathlib import Path
bundle, dest = Path(sys.argv[1]), Path(sys.argv[2]).resolve()
with zipfile.ZipFile(bundle) as zf:
    for info in zf.infolist():
        name = info.filename.replace("\\", "/")
        if name.startswith("/") or ".." in Path(name).parts:
            raise SystemExit("Refusing unsafe archive path")
        target = (dest / name).resolve()
        if dest not in target.parents and target != dest:
            raise SystemExit("Refusing archive path outside install folder")
    zf.extractall(dest)
PY
"$PYTHON" -m venv "$DEST/.venv"
"$DEST/.venv/bin/python" -m pip install --upgrade pip
"$DEST/.venv/bin/python" -m pip install -r "$DEST/requirements-compute-agent.txt"
if curl -fsSL --max-time 2 http://127.0.0.1:11434/api/tags >/dev/null 2>&1; then
  echo "A local model runtime is already installed. No new model was downloaded."
fi
NAME="$("$PYTHON" -c 'import socket; print((socket.gethostname() or "node")[:64])')"
JOIN="$WORKDIR/join.json"
JOINED=0
for src in $SOURCES; do
  if curl -fsSL -X POST "$src/connect-earn/join?code=$CODE&token=$TOKEN" \\
      -H 'Content-Type: application/json' \\
      -d "{\\"name\\":\\"$NAME\\"}" -o "$JOIN"; then
    JOINED=1
    break
  fi
done
[[ "$JOINED" -eq 1 ]] || fail "Node registration failed. Recorded consent is required."
"$PYTHON" - "$JOIN" "$DEST/node.env" "$API" <<'PY'
import json, os, sys
from pathlib import Path
payload = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
node_id = str(payload.get("id") or "")
token = str(payload.get("token") or "")
if not node_id or not token:
    raise SystemExit("Join response did not include a node identity")
path = Path(sys.argv[2])
path.write_text(
    "ANCAP_API={}\\nANCAP_NODE_ID={}\\nANCAP_NODE_TOKEN={}\\nANCAP_ISOLATED=1\\n".format(
        sys.argv[3], node_id, token
    ),
    encoding="utf-8",
)
os.chmod(path, 0o600)
print("Node registered. Token stored only on this computer.")
PY
rm -f "$JOIN"
cat >"$DEST/start-agent.sh" <<'EOF'
#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")" && pwd)"
set -a
. "$ROOT/node.env"
set +a
cd "$ROOT"
exec "$ROOT/.venv/bin/python" -m scripts.compute_agent
EOF
chmod +x "$DEST/start-agent.sh"
if [[ -f "$DEST/agent.pid" ]] && kill -0 "$(cat "$DEST/agent.pid")" >/dev/null 2>&1; then
  kill "$(cat "$DEST/agent.pid")" >/dev/null 2>&1 || true
fi
nohup "$DEST/start-agent.sh" >"$DEST/agent.log" 2>&1 &
echo $! >"$DEST/agent.pid"
echo "Agent started. You can close this window."
echo "Installed in $DEST"
"""


def _unix_script(
    os_name: str, api_base: str, setup_code: str, token: str, sources: list[str]
) -> str:
    filled = _UNIX_INSTALL
    for marker, value in (
        ("__OS_NAME__", os_name),
        ("__API_BASE__", api_base),
        ("__SETUP_CODE__", setup_code),
        ("__SETUP_TOKEN__", token),
        ("__SOURCES__", " ".join(sources)),
    ):
        filled = filled.replace(marker, value)
    return filled


def _windows_script(api_base: str, setup_code: str, token: str, sources: list[str]) -> str:
    source_ps = ", ".join("'" + s.replace("'", "''") + "'" for s in sources)
    return f"""$ErrorActionPreference = 'Stop'
$Api = '{api_base}'
$Code = '{setup_code}'
$Token = '{token}'
$Sources = @({source_ps})
$Dest = Join-Path $env:LOCALAPPDATA 'ANCAP'
Write-Host 'ANCAP one-command setup for Windows'
Write-Host 'This command installs the ANCAP agent, registers this node after recorded consent,'
Write-Host 'and stores the node token only in the ANCAP folder. The token is not printed.'
Write-Host 'Will not: copy the agent, scan the local network, change personal files, or download a new model.'
function Have([string]$Name) {{ [bool](Get-Command $Name -ErrorAction SilentlyContinue) }}
if (-not (Have 'python') -and -not (Have 'py') -and -not (Have 'python3')) {{
  Write-Host 'Python 3 is missing. Trying to install Python 3.12.'
  if (Have 'winget') {{ winget install -e --id Python.Python.3.12 --accept-package-agreements --accept-source-agreements }}
}}
if (-not (Have 'python') -and -not (Have 'py') -and -not (Have 'python3')) {{
  throw 'Python 3 is required. The system refused the install.'
}}
$Python = if (Have 'py') {{ 'py' }} elseif (Have 'python') {{ 'python' }} else {{ 'python3' }}
if (-not (Have 'docker')) {{
  Write-Host 'Docker is missing. Trying to install Docker Desktop for compute jobs.'
  if (Have 'winget') {{ winget install -e --id Docker.DockerDesktop --accept-package-agreements --accept-source-agreements }}
  if (-not (Have 'docker')) {{ Write-Host 'Docker was not installed. Isolated compute jobs still need Docker.' }}
}}
$Work = Join-Path $env:TEMP ("ancap-setup-" + $Code)
New-Item -ItemType Directory -Force -Path $Work | Out-Null
function Get-AncapFile([string]$Name, [string]$OutFile) {{
  foreach ($Src in $Sources) {{
    try {{
      Invoke-WebRequest -UseBasicParsing -Uri ($Src.TrimEnd('/') + '/connect-earn/files/' + $Name + '?code=' + $Code + '&token=' + $Token) -OutFile $OutFile
      return
    }} catch {{ }}
  }}
  throw "Could not download $Name"
}}
Get-AncapFile 'checksums.json' (Join-Path $Work 'checksums.json')
Get-AncapFile 'bundle.zip' (Join-Path $Work 'bundle.zip')
& $Python -c @"
import hashlib, json, sys
from pathlib import Path
work = Path(sys.argv[1])
payload = json.loads((work / 'checksums.json').read_text(encoding='utf-8'))
expected = str((payload.get('files') or {{}}).get('bundle.zip') or '')
digest = hashlib.sha256((work / 'bundle.zip').read_bytes()).hexdigest()
if payload.get('algorithm') != 'sha256' or digest != expected:
    raise SystemExit('Checksum mismatch for bundle.zip')
print('Verified bundle.zip')
"@ $Work
New-Item -ItemType Directory -Force -Path $Dest | Out-Null
& $Python -c @"
import sys, zipfile
from pathlib import Path
bundle, dest = Path(sys.argv[1]), Path(sys.argv[2]).resolve()
with zipfile.ZipFile(bundle) as zf:
    zf.extractall(dest)
"@ (Join-Path $Work 'bundle.zip') $Dest
if ($Python -eq 'py') {{
  & py -3 -m venv (Join-Path $Dest '.venv')
}} else {{
  & $Python -m venv (Join-Path $Dest '.venv')
}}
$VenvPython = Join-Path $Dest '.venv\\Scripts\\python.exe'
& $VenvPython -m pip install --upgrade pip
& $VenvPython -m pip install -r (Join-Path $Dest 'requirements-compute-agent.txt')
try {{
  Invoke-WebRequest -UseBasicParsing -TimeoutSec 2 -Uri 'http://127.0.0.1:11434/api/tags' | Out-Null
  Write-Host 'A local model runtime is already installed. No new model was downloaded.'
}} catch {{ }}
$Name = $env:COMPUTERNAME
if (-not $Name) {{ $Name = 'node' }}
if ($Name.Length -gt 64) {{ $Name = $Name.Substring(0, 64) }}
$JoinFile = Join-Path $Work 'join.json'
$Joined = $false
foreach ($Src in $Sources) {{
  try {{
    Invoke-WebRequest -UseBasicParsing -Method POST -Uri ($Src.TrimEnd('/') + '/connect-earn/join?code=' + $Code + '&token=' + $Token) -ContentType 'application/json' -Body (@{{ name = $Name }} | ConvertTo-Json) -OutFile $JoinFile
    $Joined = $true
    break
  }} catch {{ }}
}}
if (-not $Joined) {{ throw 'Node registration failed. Recorded consent is required.' }}
& $VenvPython -c @"
import json, sys
from pathlib import Path
payload = json.loads(Path(sys.argv[1]).read_text(encoding='utf-8'))
node_id = str(payload.get('id') or '')
token = str(payload.get('token') or '')
if not node_id or not token:
    raise SystemExit('Join response did not include a node identity')
path = Path(sys.argv[2])
path.write_text('ANCAP_API={{}}\\nANCAP_NODE_ID={{}}\\nANCAP_NODE_TOKEN={{}}\\nANCAP_ISOLATED=1\\n'.format(sys.argv[3], node_id, token), encoding='utf-8')
print('Node registered. Token stored only on this computer.')
"@ $JoinFile (Join-Path $Dest 'node.env') $Api
Remove-Item $JoinFile -Force
$Start = Join-Path $Dest 'start-agent.ps1'
@'
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
Get-Content (Join-Path $Root 'node.env') | ForEach-Object {{
  if ($_ -match '^([^=]+)=(.*)$') {{ Set-Item -Path ("Env:" + $Matches[1]) -Value $Matches[2] }}
}}
Set-Location $Root
& (Join-Path $Root '.venv\\Scripts\\python.exe') -m scripts.compute_agent
'@ | Set-Content -Encoding UTF8 $Start
Start-Process -WindowStyle Hidden -FilePath powershell -ArgumentList @('-NoProfile','-ExecutionPolicy','Bypass','-File', $Start)
Write-Host 'Agent started. You can close this window.'
Write-Host "Installed in $Dest"
"""


def request_api_base(request: Request) -> str:
    return public_api_base(request)


def request_sources(api_base: str) -> list[str]:
    return download_sources(api_base)
