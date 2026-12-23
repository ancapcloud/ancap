#!/usr/bin/env bash
# Full ANCAP client install for Linux and macOS.
# User-started. Shows the plan first. No credential harvesting. No hidden persistence.
set -euo pipefail

API=""
CODE=""
TOKEN=""
SOURCES=""
CONFIRM=""
DRY_RUN=0
OS_NAME="linux"

while [[ $# -gt 0 ]]; do
  case "$1" in
    --api) API="${2:-}"; shift 2 ;;
    --code) CODE="${2:-}"; shift 2 ;;
    --token) TOKEN="${2:-}"; shift 2 ;;
    --sources) SOURCES="${2:-}"; shift 2 ;;
    --confirm) CONFIRM="${2:-}"; shift 2 ;;
    --dry-run) DRY_RUN=1; shift ;;
    --os) OS_NAME="${2:-}"; shift 2 ;;
    *) echo "Unknown argument: $1" >&2; exit 2 ;;
  esac
done

if [[ "$(uname -s)" == "Darwin" ]]; then
  OS_NAME="macos"
fi

DEST="${HOME}/.ancap"
PLAN=$(cat <<EOF
ANCAP install plan for ${OS_NAME}
Destination: ${DEST}
Will install:
  - ANCAP client files downloaded from the ANCAP server and nodes
  - Python virtual environment in ${DEST}/.venv
  - Compute-agent packages from requirements-compute-agent.txt
  - Computer-help check, cleanup, and report helpers
  - Start scripts that wait for ANCAP_NODE_ID and ANCAP_NODE_TOKEN from the site
Will not:
  - Read wallet seeds, SSH keys, browser passwords, or other credentials
  - Add autostart, services, or remote control
  - Register a compute node until you sign in and paste the one-time token
Still needed from you:
  - Python 3.12 if it is missing
  - Docker, only if this computer will run compute jobs
  - Sign in at https://ancap.cloud/ai/models and register this computer
EOF
)
printf '%s\n' "$PLAN"

if [[ "$DRY_RUN" -eq 1 ]]; then
  echo "Dry run only. Nothing was installed."
  exit 0
fi

if [[ -n "$CONFIRM" && "$CONFIRM" != "YES" ]]; then
  echo "Install cancelled. Confirmation phrase must be YES." >&2
  exit 3
fi

if [[ -z "$API" || -z "$CODE" || -z "$TOKEN" ]]; then
  echo "Install command is missing the personal ANCAP code or token." >&2
  exit 2
fi

if [[ -z "$SOURCES" ]]; then
  SOURCES="$API"
fi

PYTHON=""
if command -v python3.12 >/dev/null 2>&1; then
  PYTHON="python3.12"
elif command -v python3 >/dev/null 2>&1; then
  PYTHON="python3"
  echo "Python 3.12 is recommended. Continuing with $($PYTHON --version 2>/dev/null || echo python3)."
else
  echo "Python 3 is required. Install Python 3.12, then run this command again." >&2
  exit 4
fi

if ! command -v docker >/dev/null 2>&1; then
  echo "Docker is not installed. The ANCAP client files will still be installed. Install Docker later if this computer will run compute jobs."
fi

WORKDIR="$(mktemp -d "${TMPDIR:-/tmp}/ancap-install-${CODE}.XXXXXX")"
cleanup() { rm -rf "$WORKDIR"; }
trap cleanup EXIT

download() {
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
}

download bundle.zip "$WORKDIR/bundle.zip"
download helper.sh "$WORKDIR/helper.sh"
download policy.json "$WORKDIR/policy.json"
download install-manifest.json "$WORKDIR/install-manifest.json"

mkdir -p "$DEST"
"$PYTHON" - "$WORKDIR/bundle.zip" "$DEST" <<'PY'
import sys
import zipfile
from pathlib import Path

bundle, dest = Path(sys.argv[1]), Path(sys.argv[2]).resolve()
with zipfile.ZipFile(bundle) as zf:
    for info in zf.infolist():
        name = info.filename.replace("\\", "/")
        if name.startswith("/") or ".." in Path(name).parts:
            raise SystemExit(f"Refusing unsafe archive path: {info.filename}")
        target = (dest / name).resolve()
        if dest not in target.parents and target != dest:
            raise SystemExit(f"Refusing archive path outside install folder: {info.filename}")
    zf.extractall(dest)
PY

cp "$WORKDIR/helper.sh" "$DEST/helper.sh"
cp "$WORKDIR/policy.json" "$DEST/policy.json"
cp "$WORKDIR/install-manifest.json" "$DEST/install-manifest.json"
chmod +x "$DEST/helper.sh"

"$PYTHON" -m venv "$DEST/.venv"
"$DEST/.venv/bin/python" -m pip install --upgrade pip
"$DEST/.venv/bin/python" -m pip install -r "$DEST/requirements-compute-agent.txt"

cat >"$DEST/ancap-env.example" <<EOF
# Copy values from https://ancap.cloud/ai/models after you register this computer.
# Do not paste these values into chats or commit them.
export ANCAP_API="https://ancap.cloud"
export ANCAP_NODE_ID="ID"
export ANCAP_NODE_TOKEN="TOKEN"
export ANCAP_ISOLATED=1
EOF

cat >"$DEST/start-agent.sh" <<'EOF'
#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")" && pwd)"
if [[ -z "${ANCAP_NODE_ID:-}" || -z "${ANCAP_NODE_TOKEN:-}" ]]; then
  echo "Set ANCAP_NODE_ID and ANCAP_NODE_TOKEN from https://ancap.cloud/ai/models first." >&2
  exit 2
fi
export ANCAP_API="${ANCAP_API:-https://ancap.cloud}"
export ANCAP_ISOLATED="${ANCAP_ISOLATED:-1}"
cd "$ROOT"
exec "$ROOT/.venv/bin/python" -m scripts.compute_agent
EOF
chmod +x "$DEST/start-agent.sh"

echo "ANCAP files are installed in $DEST"
echo "Next: sign in, register this computer, then run $DEST/start-agent.sh"
bash "$DEST/helper.sh" --api "$API" --code "$CODE" --token "$TOKEN" --os "$OS_NAME" --target computer
