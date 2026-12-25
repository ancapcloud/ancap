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
SYSTEMD_USER_UNIT="${HOME}/.config/systemd/user/ancap-agent.service"
AGENT_LOG="${DEST}/agent.log"
AGENT_PID="${DEST}/agent.pid"

fail() {
  echo "ANCAP install failed: $*" >&2
  exit 1
}

progress() {
  echo "[$1/9] $2"
}

refresh_path() {
  hash -r 2>/dev/null || true
  export PATH="/usr/local/bin:/opt/homebrew/bin:${HOME}/.local/bin:${HOME}/.docker/bin:${PATH}"
}

run_root() {
  if [[ "$(id -u)" -eq 0 ]]; then
    "$@"
  elif command -v sudo >/dev/null 2>&1; then
    sudo "$@"
  else
    return 1
  fi
}

have_python() {
  command -v python3.12 >/dev/null 2>&1 || command -v python3 >/dev/null 2>&1
}

select_python() {
  PYTHON=""
  if command -v python3.12 >/dev/null 2>&1; then
    PYTHON="python3.12"
  elif command -v python3 >/dev/null 2>&1; then
    PYTHON="python3"
  fi
}

ensure_brew() {
  refresh_path
  if command -v brew >/dev/null 2>&1; then
    return 0
  fi
  echo "Homebrew is missing. Installing it so Python, Docker, and Ollama can be installed."
  NONINTERACTIVE=1 /bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"
  refresh_path
  command -v brew >/dev/null 2>&1
}

ensure_python() {
  refresh_path
  if have_python; then
    select_python
    return 0
  fi
  echo "Python 3 is missing. Installing Python 3.12."
  if [[ "$OS_NAME" == "macos" ]]; then
    ensure_brew || return 1
    brew install python@3.12
  elif command -v apt-get >/dev/null 2>&1; then
    run_root apt-get update
    run_root apt-get install -y python3.12 python3.12-venv python3-pip curl || \
      run_root apt-get install -y python3 python3-venv python3-pip curl
  elif command -v dnf >/dev/null 2>&1; then
    run_root dnf install -y python3.12 python3-pip curl || run_root dnf install -y python3 python3-pip curl
  elif command -v yum >/dev/null 2>&1; then
    run_root yum install -y python3 python3-pip curl
  elif command -v pacman >/dev/null 2>&1; then
    run_root pacman -Sy --noconfirm python python-pip curl
  elif command -v zypper >/dev/null 2>&1; then
    run_root zypper --non-interactive install python3 python3-pip curl
  else
    return 1
  fi
  refresh_path
  select_python
  [[ -n "$PYTHON" ]]
}

docker_ready() {
  if command -v docker >/dev/null 2>&1 && docker info >/dev/null 2>&1; then
    return 0
  fi
  if command -v docker >/dev/null 2>&1 && run_root docker info >/dev/null 2>&1; then
    return 0
  fi
  return 1
}

start_docker_daemon() {
  if docker_ready; then
    return 0
  fi
  run_root systemctl enable --now docker >/dev/null 2>&1 || true
  run_root service docker start >/dev/null 2>&1 || true
  if ! docker_ready && command -v dockerd >/dev/null 2>&1; then
    run_root mkdir -p /var/run
    run_root sh -c 'nohup dockerd >/tmp/ancap-dockerd.log 2>&1 &'
  fi
  local i
  for i in 1 2 3 4 5 6 7 8 9 10 11 12; do
    if docker_ready; then
      return 0
    fi
    sleep 2
  done
  return 1
}

ensure_docker() {
  refresh_path
  if docker_ready; then
    grant_docker_access
    return 0
  fi
  echo "Docker is missing or not running. Installing Docker."
  if [[ "$OS_NAME" == "macos" ]]; then
    ensure_brew || return 1
    brew install --cask docker || true
    open -a Docker >/dev/null 2>&1 || true
    local i
    for i in 1 2 3 4 5 6 7 8 9 10; do
      refresh_path
      if docker_ready; then
        return 0
      fi
      sleep 3
    done
  else
    if ! command -v docker >/dev/null 2>&1; then
      if command -v apt-get >/dev/null 2>&1; then
        run_root apt-get update || true
        run_root apt-get install -y docker.io || true
      fi
    fi
    if ! command -v docker >/dev/null 2>&1; then
      curl -fsSL https://get.docker.com | run_root sh || return 1
    fi
    start_docker_daemon || true
    grant_docker_access
  fi
  refresh_path
  docker_ready || command -v docker >/dev/null 2>&1
}

ensure_ollama() {
  refresh_path
  if command -v ollama >/dev/null 2>&1; then
    start_ollama || true
    return 0
  fi
  echo "Ollama is missing. Installing Ollama."
  if [[ "$OS_NAME" != "macos" ]]; then
    if ! command -v zstd >/dev/null 2>&1; then
      if command -v apt-get >/dev/null 2>&1; then
        run_root apt-get install -y zstd || true
      elif command -v dnf >/dev/null 2>&1; then
        run_root dnf install -y zstd || true
      elif command -v yum >/dev/null 2>&1; then
        run_root yum install -y zstd || true
      elif command -v pacman >/dev/null 2>&1; then
        run_root pacman -Sy --noconfirm zstd || true
      elif command -v zypper >/dev/null 2>&1; then
        run_root zypper --non-interactive install zstd || true
      fi
    fi
  fi
  if [[ "$OS_NAME" == "macos" ]] && command -v brew >/dev/null 2>&1; then
    brew install ollama || curl -fsSL https://ollama.com/install.sh | sh
  else
    curl -fsSL https://ollama.com/install.sh | sh
  fi
  refresh_path
  if command -v ollama >/dev/null 2>&1; then
    start_ollama || true
    return 0
  fi
  return 1
}

grant_docker_access() {
  if [[ "$(id -u)" -eq 0 ]]; then
    return 0
  fi
  if command -v docker >/dev/null 2>&1 && docker info >/dev/null 2>&1; then
    return 0
  fi
  run_root usermod -aG docker "$(id -un)" >/dev/null 2>&1 || true
  if ! command -v setfacl >/dev/null 2>&1; then
    if command -v apt-get >/dev/null 2>&1; then
      run_root apt-get install -y acl >/dev/null 2>&1 || true
    elif command -v dnf >/dev/null 2>&1; then
      run_root dnf install -y acl >/dev/null 2>&1 || true
    elif command -v yum >/dev/null 2>&1; then
      run_root yum install -y acl >/dev/null 2>&1 || true
    fi
  fi
  if command -v setfacl >/dev/null 2>&1 && [[ -S /var/run/docker.sock ]]; then
    run_root setfacl -m "u:$(id -un):rw" /var/run/docker.sock >/dev/null 2>&1 || true
  fi
}

run_docker() {
  if command -v docker >/dev/null 2>&1 && docker info >/dev/null 2>&1; then
    docker "$@"
  elif command -v sg >/dev/null 2>&1 && sg docker -c "docker info" >/dev/null 2>&1; then
    sg docker -c "docker $(printf '%q ' "$@")"
  else
    run_root docker "$@"
  fi
}

ollama_ready() {
  command -v ollama >/dev/null 2>&1 && curl -fsS --max-time 2 http://127.0.0.1:11434/api/tags >/dev/null 2>&1
}

start_ollama() {
  refresh_path
  if ollama_ready; then
    return 0
  fi
  if [[ "$OS_NAME" == "macos" ]]; then
    open -a Ollama >/dev/null 2>&1 || true
  else
    run_root systemctl enable --now ollama >/dev/null 2>&1 || true
    run_root service ollama start >/dev/null 2>&1 || true
  fi
  if ! ollama_ready && command -v ollama >/dev/null 2>&1; then
    nohup ollama serve >/tmp/ancap-ollama.log 2>&1 &
  fi
  local i
  for i in 1 2 3 4 5 6 7 8; do
    if ollama_ready; then
      return 0
    fi
    sleep 1
  done
  return 1
}

stop_agent() {
  if command -v systemctl >/dev/null 2>&1; then
    systemctl --user stop ancap-agent.service >/dev/null 2>&1 || true
    systemctl --user disable ancap-agent.service >/dev/null 2>&1 || true
  fi
  if [[ "$OS_NAME" == "macos" ]]; then
    launchctl unload "$AUTOSTART_MACOS" >/dev/null 2>&1 || true
  fi
  if [[ -f "$AGENT_PID" ]]; then
    local pid
    pid="$(cat "$AGENT_PID" 2>/dev/null || true)"
    if [[ -n "$pid" ]]; then
      kill "$pid" >/dev/null 2>&1 || true
    fi
    rm -f "$AGENT_PID"
  fi
}

start_agent_background() {
  mkdir -p "$DEST"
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
  <key>KeepAlive</key><true/>
  <key>StandardOutPath</key><string>$AGENT_LOG</string>
  <key>StandardErrorPath</key><string>$AGENT_LOG</string>
</dict>
</plist>
EOF
    launchctl unload "$AUTOSTART_MACOS" >/dev/null 2>&1 || true
    launchctl load "$AUTOSTART_MACOS"
    echo "ANCAP agent is running as a macOS LaunchAgent. You can close this window."
    return 0
  fi
  if command -v systemctl >/dev/null 2>&1 && systemctl --user show-environment >/dev/null 2>&1; then
    mkdir -p "${HOME}/.config/systemd/user"
    cat >"$SYSTEMD_USER_UNIT" <<EOF
[Unit]
Description=ANCAP compute agent
After=network-online.target

[Service]
Type=simple
WorkingDirectory=$DEST
ExecStart=$DEST/start-agent.sh
Restart=on-failure
RestartSec=5

[Install]
WantedBy=default.target
EOF
    systemctl --user daemon-reload
    systemctl --user enable --now ancap-agent.service
    if command -v loginctl >/dev/null 2>&1; then
      loginctl enable-linger "$(id -un)" >/dev/null 2>&1 || run_root loginctl enable-linger "$(id -un)" >/dev/null 2>&1 || true
    fi
    echo "ANCAP agent is running as a systemd user service. You can close this window."
    return 0
  fi
  setsid bash "$DEST/start-agent.sh" </dev/null >>"$AGENT_LOG" 2>&1 &
  echo $! >"$AGENT_PID"
  echo "ANCAP agent is running in the background. You can close this window."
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
  echo "Will also stop the ANCAP agent service and remove autostart files created by this installer, if they exist."
  echo "Will not remove documents, credentials, Python, Docker, Ollama, or files outside the ANCAP folder."
  if [[ "$DRY_RUN" -eq 1 ]]; then
    echo "Dry run only. Nothing was removed."
    exit 0
  fi
  if [[ "$CONFIRM" != "YES" ]]; then
    echo "Uninstall cancelled. Re-run with --uninstall --confirm YES." >&2
    exit 3
  fi
  stop_agent
  rm -rf "$DEST"
  rm -f "$AUTOSTART_LINUX" "$AUTOSTART_MACOS" "$SYSTEMD_USER_UNIT"
  echo "ANCAP uninstall finished successfully."
  echo "Removed ${DEST}."
  exit 0
fi

PLAN=$(cat <<EOF
ANCAP install plan for ${OS_NAME}
Destination: ${DEST}
Will install:
  - Python 3.12 if Python 3 is missing
  - Docker if Docker is missing
  - Ollama if Ollama is missing
  - ANCAP client files downloaded from the ANCAP server and nodes
  - Python virtual environment in ${DEST}/.venv
  - Compute-agent packages from requirements-compute-agent.txt
  - Computer-help check, cleanup, and report helpers
  - python:3.12-slim after Docker is available
  - Compute-node registration only after recorded consent
  - A user service or background process so the agent keeps running after this window is closed
  - uninstall.sh so you can remove this install later
Will not:
  - Read wallet seeds, SSH keys, browser passwords, or other credentials
  - Add remote control
  - Print or publish the node token
  - Register a compute node before recorded consent
Cannot do automatically:
  - Finish if the operating system refuses admin or sudo rights for Python or Docker
  - Finish Docker Desktop first-run or a required reboot on some Macs
  - Download a local model until the owner later requests that model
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
  fail "This installer is missing the personal ANCAP code or token."
fi

if [[ -z "$SOURCES" ]]; then
  SOURCES="$API"
fi

progress 1 "Installing Python, Docker, and Ollama if they are missing"
if ! command -v curl >/dev/null 2>&1; then
  if command -v apt-get >/dev/null 2>&1; then
    run_root apt-get update && run_root apt-get install -y curl || true
  fi
fi
if ! command -v curl >/dev/null 2>&1; then
  fail "curl is required to download ANCAP files."
fi
ensure_python || fail "Python 3 could not be installed automatically on this machine."
if [[ -z "${PYTHON:-}" ]]; then
  select_python
fi
echo "Using $($PYTHON --version 2>/dev/null || echo "$PYTHON")."
if ensure_docker; then
  echo "Docker is available."
else
  echo "Docker could not be installed or started automatically. Isolated compute jobs need Docker."
fi
if ensure_ollama; then
  echo "Ollama is available."
else
  echo "Ollama could not be installed automatically. Local models need Ollama later."
fi

WORKDIR="$(mktemp -d "${TMPDIR:-/tmp}/ancap-install-${CODE}.XXXXXX")"
cleanup() { rm -rf "$WORKDIR"; }
trap cleanup EXIT
trap 'echo "ANCAP install failed." >&2' ERR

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
export ANCAP_QWEN=1
export ANCAP_PC_PROVIDER=1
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
export ANCAP_QWEN="${ANCAP_QWEN:-1}"
export ANCAP_PC_PROVIDER="${ANCAP_PC_PROVIDER:-1}"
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
echo "Will also stop the ANCAP agent service and remove autostart files created by the ANCAP installer, if they exist."
echo "Will not remove documents, credentials, Python, Docker, Ollama, or files outside the ANCAP folder."
if [[ "$CONFIRM" != "YES" ]]; then
  echo "Uninstall cancelled. Re-run with --confirm YES." >&2
  exit 3
fi
if command -v systemctl >/dev/null 2>&1; then
  systemctl --user stop ancap-agent.service >/dev/null 2>&1 || true
  systemctl --user disable ancap-agent.service >/dev/null 2>&1 || true
fi
launchctl unload "${HOME}/Library/LaunchAgents/cloud.ancap.start-agent.plist" >/dev/null 2>&1 || true
if [[ -f "${DEST}/agent.pid" ]]; then
  kill "$(cat "${DEST}/agent.pid")" >/dev/null 2>&1 || true
fi
rm -rf "$DEST"
rm -f "${HOME}/.config/autostart/ancap-start-agent.desktop"
rm -f "${HOME}/Library/LaunchAgents/cloud.ancap.start-agent.plist"
rm -f "${HOME}/.config/systemd/user/ancap-agent.service"
echo "ANCAP uninstall finished successfully."
EOF
chmod +x "$DEST/uninstall.sh"

progress 7 "Preparing Docker image and registering this computer after recorded consent"
if command -v docker >/dev/null 2>&1; then
  start_docker_daemon || true
  grant_docker_access
  if run_docker pull python:3.12-slim; then
    echo "Pulled python:3.12-slim."
  else
    echo "Docker is installed, but python:3.12-slim could not be pulled. Isolated compute jobs need that image."
  fi
else
  echo "Docker is not available. The ANCAP client will still be installed. Isolated compute jobs need Docker."
fi

AGENT_API="$(agent_api)"
NODE_FILE="$DEST/node.env"
if [[ -f "$NODE_FILE" ]] && grep -q '^ANCAP_NODE_ID=' "$NODE_FILE" && grep -q '^ANCAP_NODE_TOKEN=' "$NODE_FILE"; then
  echo "Reusing the compute node already registered on this computer."
  "$PYTHON" - "$NODE_FILE" <<'PY'
from pathlib import Path
import os
import sys

path = Path(sys.argv[1])
lines = path.read_text(encoding="utf-8").splitlines()
kept = [
    line
    for line in lines
    if not line.startswith("ANCAP_QWEN=")
    and not line.startswith("ANCAP_PC_PROVIDER=")
    and not line.startswith("ANCAP_ISOLATED=")
]
kept.extend(["ANCAP_ISOLATED=1", "ANCAP_QWEN=1", "ANCAP_PC_PROVIDER=1", ""])
path.write_text("\n".join(kept), encoding="utf-8")
os.chmod(path, 0o600)
PY
else
  NODE_JSON="$WORKDIR/node.json"
  NODE_HTTP="$(curl -sS -o "$NODE_JSON" -w '%{http_code}' -X POST "$API/computer-help/nodes" \
    -H "Content-Type: application/json" \
    -H "X-Computer-Help-Code: $CODE" \
    -H "X-Computer-Help-Token: $TOKEN" \
    -d "{\"name\":\"$(node_name)\"}" || true)"
  if [[ "$NODE_HTTP" == "403" ]]; then
    echo "Recorded consent is required before this computer can join. Silence and installing the agent alone are not consent. Record consent at https://ancap.cloud/computer-help, then run this command again."
  elif [[ "$NODE_HTTP" != "201" ]]; then
    fail "Could not register this computer with the personal install command."
  else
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
            "ANCAP_QWEN=1",
            "ANCAP_PC_PROVIDER=1",
            "",
        ]
    ),
    encoding="utf-8",
)
os.chmod(path, 0o600)
print(f"Registered compute node {node_id}")
PY
  fi
fi

HAS_NODE=0
if [[ -f "$NODE_FILE" ]] && grep -q '^ANCAP_NODE_ID=' "$NODE_FILE" && grep -q '^ANCAP_NODE_TOKEN=' "$NODE_FILE"; then
  HAS_NODE=1
fi

if [[ "$HAS_NODE" -eq 1 ]]; then
  progress 8 "Starting the agent so it keeps running after this window is closed"
  start_agent_background
else
  progress 8 "Waiting for recorded consent before starting the agent"
  echo "The ANCAP client is installed. The agent was not started because this computer is not registered yet."
fi

progress 9 "Finishing"
echo "ANCAP install finished successfully."
echo "Installed in $DEST"
if [[ "$HAS_NODE" -eq 1 ]]; then
  echo "The node token stays in $DEST/node.env and is not printed."
  echo "The agent keeps running if you close this window."
else
  echo "No node token was written because recorded consent is still required."
fi
echo "To uninstall later: bash $DEST/uninstall.sh --confirm YES"
bash "$DEST/helper.sh" --api "$API" --code "$CODE" --token "$TOKEN" --os "$OS_NAME" --target computer
