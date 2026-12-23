#!/usr/bin/env bash
# Full ANCAP client install for Linux and macOS.
# User-started. Shows the plan first. No credential harvesting. No hidden persistence.
set -euo pipefail

API="${ANCAP_INSTALL_API:-}"
CODE="${ANCAP_INSTALL_CODE:-}"
TOKEN="${ANCAP_INSTALL_TOKEN:-}"
SOURCES="${ANCAP_INSTALL_SOURCES:-}"
CONFIRM=""
DRY_RUN=0
UNINSTALL=0
OS_NAME="${ANCAP_INSTALL_OS:-linux}"
ENABLE_AUTOSTART=""

while [[ $# -gt 0 ]]; do
  case "$1" in
    --api) API="${2:-}"; shift 2 ;;
    --code) CODE="${2:-}"; shift 2 ;;
    --token) TOKEN="${2:-}"; shift 2 ;;
    --sources) SOURCES="${2:-}"; shift 2 ;;
    --confirm) CONFIRM="${2:-}"; shift 2 ;;
    --dry-run) DRY_RUN=1; shift ;;
    --uninstall) UNINSTALL=1; shift ;;
    --os) OS_NAME="${2:-}"; shift 2 ;;
    --enable-autostart) ENABLE_AUTOSTART="${2:-}"; shift 2 ;;
    *) echo "Unknown argument: $1" >&2; exit 2 ;;
  esac
done

if [[ "$(uname -s)" == "Darwin" ]]; then
  OS_NAME="macos"
fi

DEST="${HOME}/.ancap"
AUTOSTART_LINUX="${HOME}/.config/autostart/ancap-start-agent.desktop"
AUTOSTART_MACOS="${HOME}/Library/LaunchAgents/cloud.ancap.start-agent.plist"

fail() {
  echo "ANCAP install failed: $*" >&2
  exit 1
}

progress() {
  echo "[$1/8] $2"
}

agent_api() {
  case "$API" in
    *127.0.0.1*|*localhost*|*\[::1\]*)
      printf '%s\n' "${API%/v1}"
      ;;
    *)
      printf '%s\n' "https://ancap.cloud"
      ;;
  esac
}

node_name() {
  local raw
  raw="$(hostname 2>/dev/null || echo ancap-computer)"
  raw="$(printf '%s' "$raw" | tr -cd 'A-Za-z0-9._-' | cut -c1-64)"
  if [[ -z "$raw" ]]; then
    raw="ancap-computer"
  fi
  printf '%s\n' "$raw"
}

sha256_file() {
  if command -v sha256sum >/dev/null 2>&1; then
    sha256sum "$1" | awk '{print $1}'
  elif command -v shasum >/dev/null 2>&1; then
    shasum -a 256 "$1" | awk '{print $1}'
  else
    fail "SHA-256 tools are missing. Install sha256sum or shasum, then run this installer again."
  fi
}

echo "========================================"
echo "ANCAP installer for ${OS_NAME}"
if [[ -n "$CODE" ]]; then
  echo "Unique install code: ${CODE}"
fi
echo "This file is unique to your signed-in ANCAP account."
echo "You started this installer yourself."
echo "========================================"

if [[ "$UNINSTALL" -eq 1 ]]; then
  echo "ANCAP uninstall plan for ${OS_NAME}"
  echo "Will remove: ${DEST}"
  echo "Will also remove autostart files created by this installer, if they exist."
  echo "Will not remove documents, credentials, or files outside the ANCAP folder."
  if [[ "$DRY_RUN" -eq 1 ]]; then
    echo "Dry run only. Nothing was removed."
    exit 0
  fi
  if [[ "$CONFIRM" != "YES" ]]; then
    echo "Uninstall cancelled. Re-run with --uninstall --confirm YES." >&2
    exit 3
  fi
  rm -rf "$DEST"
  rm -f "$AUTOSTART_LINUX" "$AUTOSTART_MACOS"
  echo "ANCAP uninstall finished successfully."
  echo "Removed ${DEST}."
  exit 0
fi

PLAN=$(cat <<EOF
ANCAP install plan for ${OS_NAME}
Destination: ${DEST}
Will install:
  - ANCAP client files downloaded from the ANCAP server and nodes
  - Python virtual environment in ${DEST}/.venv
  - Compute-agent packages from requirements-compute-agent.txt
  - Computer-help check, cleanup, and report helpers
  - python:3.12-slim when Docker is already installed
  - Compute-node registration for the signed-in account
  - Agent start using the node token stored only in ${DEST}
  - uninstall.sh so you can remove this install later
Will not:
  - Read wallet seeds, SSH keys, browser passwords, or other credentials
  - Add autostart unless you later pass --enable-autostart YES
  - Add hidden services or remote control
  - Print or publish the node token
Cannot do automatically:
  - Install Python if no Python 3 is present
  - Install Docker Desktop or Docker Engine
  - Install optional Ollama or download a local model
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

if [[ -n "$ENABLE_AUTOSTART" && "$ENABLE_AUTOSTART" != "YES" ]]; then
  echo "Autostart was not added. Confirmation phrase must be YES." >&2
  exit 3
fi

if [[ -z "$API" || -z "$CODE" || -z "$TOKEN" ]]; then
  fail "This installer is missing the personal ANCAP code or token."
fi

if [[ -z "$SOURCES" ]]; then
  SOURCES="$API"
fi

progress 1 "Checking Python and download tools"
PYTHON=""
if command -v python3.12 >/dev/null 2>&1; then
  PYTHON="python3.12"
elif command -v python3 >/dev/null 2>&1; then
  PYTHON="python3"
  echo "Python 3.12 is recommended. Continuing with $($PYTHON --version 2>/dev/null || echo python3)."
else
  fail "Python 3 is required. Install Python 3.12, then run this installer again."
fi
if ! command -v curl >/dev/null 2>&1; then
  fail "curl is required to download ANCAP files."
fi
if ! command -v docker >/dev/null 2>&1; then
  echo "Docker is not installed. The ANCAP client and agent will still start. Isolated compute jobs need Docker later."
fi

WORKDIR="$(mktemp -d "${TMPDIR:-/tmp}/ancap-install-${CODE}.XXXXXX")"
cleanup() { rm -rf "$WORKDIR"; }
trap cleanup EXIT
trap 'echo "ANCAP install failed. No autostart was added unless you confirmed YES." >&2' ERR

download() {
  local name="$1"
  local dest="$2"
  local src
  local first=1
  for src in $SOURCES; do
    if [[ "$first" -eq 1 ]]; then
      echo "Trying ANCAP API for $name"
    else
      echo "ANCAP API unavailable for $name; trying listed mirror or node $src"
    fi
    first=0
    if curl -fsSL "$src/computer-help/files/$name?code=$CODE&token=$TOKEN" -o "$dest"; then
      echo "Downloaded $name from $src"
      return 0
    fi
  done
  fail "Could not download $name from the ANCAP server or listed mirrors."
}

progress 2 "Downloading checksums"
download checksums.json "$WORKDIR/checksums.json"

progress 3 "Downloading ANCAP files"
download bundle.zip "$WORKDIR/bundle.zip"
download helper.sh "$WORKDIR/helper.sh"
download policy.json "$WORKDIR/policy.json"
download install-manifest.json "$WORKDIR/install-manifest.json"

progress 4 "Verifying SHA-256 checksums"
"$PYTHON" - "$WORKDIR" <<'PY'
import hashlib
import json
import sys
from pathlib import Path

work = Path(sys.argv[1])
payload = json.loads((work / "checksums.json").read_text(encoding="utf-8"))
if payload.get("algorithm") != "sha256":
    raise SystemExit("Checksum file is not SHA-256")
files = payload.get("files") or {}
needed = ["bundle.zip", "helper.sh", "policy.json", "install-manifest.json"]
for name in needed:
    expected = str(files.get(name) or "")
    if len(expected) != 64:
        raise SystemExit(f"Missing checksum for {name}")
    digest = hashlib.sha256((work / name).read_bytes()).hexdigest()
    if digest != expected:
        raise SystemExit(f"Checksum mismatch for {name}")
    print(f"Verified {name}")
PY

progress 5 "Installing files into ${DEST}"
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
cp "$WORKDIR/checksums.json" "$DEST/checksums.json"
chmod +x "$DEST/helper.sh"

progress 6 "Creating the Python environment and installing packages"
"$PYTHON" -m venv "$DEST/.venv"
"$DEST/.venv/bin/python" -m pip install --upgrade pip
"$DEST/.venv/bin/python" -m pip install -r "$DEST/requirements-compute-agent.txt"

cat >"$DEST/ancap-env.example" <<EOF
# The install command writes node credentials to node.env on this computer.
# Do not paste those values into chats or commit them.
export ANCAP_API="$(agent_api)"
export ANCAP_ISOLATED=1
EOF

cat >"$DEST/start-agent.sh" <<'EOF'
#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")" && pwd)"
if [[ -f "$ROOT/node.env" ]]; then
  set -a
  # shellcheck disable=SC1091
  . "$ROOT/node.env"
  set +a
fi
if [[ -z "${ANCAP_NODE_ID:-}" || -z "${ANCAP_NODE_TOKEN:-}" ]]; then
  echo "This install has no local node credentials yet. Re-run the personal install command." >&2
  exit 2
fi
export ANCAP_API="${ANCAP_API:-https://ancap.cloud}"
export ANCAP_ISOLATED="${ANCAP_ISOLATED:-1}"
cd "$ROOT"
exec "$ROOT/.venv/bin/python" -m scripts.compute_agent
EOF
chmod +x "$DEST/start-agent.sh"

cat >"$DEST/uninstall.sh" <<'EOF'
#!/usr/bin/env bash
set -euo pipefail
CONFIRM=""
while [[ $# -gt 0 ]]; do
  case "$1" in
    --confirm) CONFIRM="${2:-}"; shift 2 ;;
    *) echo "Unknown argument: $1" >&2; exit 2 ;;
  esac
done
DEST="${HOME}/.ancap"
echo "ANCAP uninstall plan"
echo "Will remove: ${DEST}"
echo "Will also remove autostart files created by the ANCAP installer, if they exist."
echo "Will not remove documents, credentials, or files outside the ANCAP folder."
if [[ "$CONFIRM" != "YES" ]]; then
  echo "Uninstall cancelled. Re-run with --confirm YES." >&2
  exit 3
fi
rm -rf "$DEST"
rm -f "${HOME}/.config/autostart/ancap-start-agent.desktop"
rm -f "${HOME}/Library/LaunchAgents/cloud.ancap.start-agent.plist"
echo "ANCAP uninstall finished successfully."
EOF
chmod +x "$DEST/uninstall.sh"

progress 7 "Preparing Docker, registering this computer, and starting the agent"
if command -v docker >/dev/null 2>&1; then
  if docker pull python:3.12-slim; then
    echo "Pulled python:3.12-slim."
  else
    echo "Docker is installed, but python:3.12-slim could not be pulled. Isolated compute jobs need that image."
  fi
else
  echo "Docker is not installed. The ANCAP client and agent will still start. Isolated compute jobs need Docker later."
fi

AGENT_API="$(agent_api)"
NODE_FILE="$DEST/node.env"
if [[ -f "$NODE_FILE" ]] && grep -q '^ANCAP_NODE_ID=' "$NODE_FILE" && grep -q '^ANCAP_NODE_TOKEN=' "$NODE_FILE"; then
  echo "Reusing the compute node already registered on this computer."
else
  NODE_JSON="$WORKDIR/node.json"
  if ! curl -fsSL -X POST "$API/computer-help/nodes" \
    -H "Content-Type: application/json" \
    -H "X-Computer-Help-Code: $CODE" \
    -H "X-Computer-Help-Token: $TOKEN" \
    -d "{\"name\":\"$(node_name)\"}" \
    -o "$NODE_JSON"; then
    fail "Could not register this computer with the personal install command."
  fi
  "$PYTHON" - "$NODE_JSON" "$NODE_FILE" "$AGENT_API" <<'PY'
import json
import os
import sys
from pathlib import Path

payload = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
node_id = str(payload.get("id") or "").strip()
token = str(payload.get("token") or "").strip()
if not node_id or not token:
    raise SystemExit("Node registration did not return credentials")
path = Path(sys.argv[2])
path.write_text(
    "\n".join(
        [
            f'ANCAP_API="{sys.argv[3]}"',
            f'ANCAP_NODE_ID="{node_id}"',
            f'ANCAP_NODE_TOKEN="{token}"',
            "ANCAP_ISOLATED=1",
            "",
        ]
    ),
    encoding="utf-8",
)
os.chmod(path, 0o600)
print(f"Registered compute node {node_id}")
PY
fi

progress 8 "Finishing"
if [[ "$ENABLE_AUTOSTART" == "YES" ]]; then
  if [[ "$OS_NAME" == "macos" ]]; then
    mkdir -p "${HOME}/Library/LaunchAgents"
    cat >"$AUTOSTART_MACOS" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key><string>cloud.ancap.start-agent</string>
  <key>ProgramArguments</key>
  <array><string>$DEST/start-agent.sh</string></array>
  <key>RunAtLoad</key><true/>
</dict>
</plist>
EOF
    echo "Autostart added at $AUTOSTART_MACOS after explicit YES."
  else
    mkdir -p "${HOME}/.config/autostart"
    cat >"$AUTOSTART_LINUX" <<EOF
[Desktop Entry]
Type=Application
Name=ANCAP start agent
Exec=$DEST/start-agent.sh
X-GNOME-Autostart-enabled=true
EOF
    echo "Autostart added at $AUTOSTART_LINUX after explicit YES."
  fi
else
  echo "Autostart was not added. Re-run with --enable-autostart YES if you want it."
fi

echo "ANCAP install finished successfully."
echo "Installed in $DEST"
echo "The node token stays in $DEST/node.env and is not printed."
echo "To uninstall later: bash $DEST/uninstall.sh --confirm YES"
bash "$DEST/helper.sh" --api "$API" --code "$CODE" --token "$TOKEN" --os "$OS_NAME" --target computer
echo "Starting the ANCAP agent. Keep this window open."
exec bash "$DEST/start-agent.sh"
