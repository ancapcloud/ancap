#!/usr/bin/env bash
# ANCAP computer/server help helper for Linux and macOS.
# User-run only. No persistence, no remote control, no credential collection.
set -euo pipefail

API=""
CODE=""
TOKEN=""
TARGET="computer"
CONFIRM=""
OFFLINE=0
OS_NAME="linux"

while [[ $# -gt 0 ]]; do
  case "$1" in
    --api) API="${2:-}"; shift 2 ;;
    --code) CODE="${2:-}"; shift 2 ;;
    --token) TOKEN="${2:-}"; shift 2 ;;
    --target) TARGET="${2:-}"; shift 2 ;;
    --confirm-cleanup) CONFIRM="${2:-}"; shift 2 ;;
    --offline) OFFLINE=1; shift ;;
    --os) OS_NAME="${2:-}"; shift 2 ;;
    *) echo "Unknown argument: $1" >&2; exit 2 ;;
  esac
done

if [[ "$(uname -s)" == "Darwin" ]]; then
  OS_NAME="macos"
fi

WORKDIR="${TMPDIR:-/tmp}/ancap-computer-help-${CODE:-local}"
mkdir -p "$WORKDIR"
REPORT_FILE="$WORKDIR/report.txt"

json_escape() {
  python3 -c 'import json,sys; print(json.dumps(sys.stdin.read()))' <<<"$1" 2>/dev/null || printf '"%s"' "$1"
}

disk_free_gb() {
  df -Pk "${HOME:-/}" | awk 'NR==2 {printf "%.1f", $4/1024/1024}'
}

mem_total_mb() {
  if [[ "$OS_NAME" == "macos" ]]; then
    sysctl -n hw.memsize 2>/dev/null | awk '{printf "%d", $1/1024/1024}'
  else
    awk '/MemTotal/ {printf "%d", $2/1024}' /proc/meminfo
  fi
}

have_cmd() {
  command -v "$1" >/dev/null 2>&1 && echo true || echo false
}

collect_facts() {
  local python_ok docker_ok curl_ok disk mem
  python_ok="$(have_cmd python3)"
  docker_ok="$(have_cmd docker)"
  curl_ok="$(have_cmd curl)"
  disk="$(disk_free_gb)"
  mem="$(mem_total_mb)"
  FACTS=$(cat <<EOF
{"os":"$OS_NAME","hostname":"$(hostname)","disk_free_gb":${disk:-0},"memory_mb":${mem:-0},"python3":$python_ok,"docker":$docker_ok,"curl":$curl_ok,"target":"$TARGET"}
EOF
)
}

safe_path() {
  local path="$1"
  local lowered
  lowered="$(printf '%s' "$path" | tr '[:upper:]' '[:lower:]')"
  case "$lowered" in
    *documents*|*desktop*|*downloads*|*.ssh*|*.gnupg*|*credentials*|*keychain*|*password*|*wallet*|*token*|*secret*|*.pem*|*id_rsa*|*/etc/*|*/usr/*|*/bin/*|*/sbin/*|*/system/*|*/library/keychains*)
      return 1
      ;;
  esac
  return 0
}

preview_cleanup() {
  CLEAN_ITEMS=()
  CLEAN_PATHS=()
  local temp_root="${TMPDIR:-/tmp}"
  local cutoff
  cutoff="$(date -v-7d +%s 2>/dev/null || date -d '7 days ago' +%s)"
  if [[ -d "$temp_root" ]]; then
    while IFS= read -r -d '' file; do
      if safe_path "$file"; then
        CLEAN_PATHS+=("$file")
        CLEAN_ITEMS+=("user_temp:$file")
      fi
    done < <(find "$temp_root" -xdev -type f -mtime +7 -user "$(id -un)" -print0 2>/dev/null | head -c 200000)
  fi
  if [[ -d "${HOME}/.cache/pip" ]] && safe_path "${HOME}/.cache/pip"; then
    CLEAN_PATHS+=("${HOME}/.cache/pip")
    CLEAN_ITEMS+=("pip_cache:${HOME}/.cache/pip")
  fi
  if [[ -d "${HOME}/.cache/thumbnails" ]] && safe_path "${HOME}/.cache/thumbnails"; then
    CLEAN_PATHS+=("${HOME}/.cache/thumbnails")
    CLEAN_ITEMS+=("thumbnails:${HOME}/.cache/thumbnails")
  fi
}

print_preview() {
  echo "Cleanup preview (nothing has been deleted):"
  if [[ ${#CLEAN_ITEMS[@]} -eq 0 ]]; then
    echo "  No regenerable cache or old temp files matched the allowlist."
    return
  fi
  local item
  for item in "${CLEAN_ITEMS[@]}"; do
    echo "  - $item"
  done
  echo "Documents, credentials, and system files are excluded."
  echo "To remove the listed items, re-run with --confirm-cleanup YES"
}

apply_cleanup() {
  local path
  for path in "${CLEAN_PATHS[@]}"; do
    if ! safe_path "$path"; then
      echo "Skipped unsafe path: $path" >&2
      continue
    fi
    if [[ -f "$path" ]]; then
      rm -f -- "$path"
    elif [[ -d "$path" ]]; then
      case "$path" in
        "${HOME}/.cache/pip"|"${HOME}/.cache/thumbnails")
          rm -rf -- "$path"
          ;;
      esac
    fi
  done
}

write_local_report() {
  {
    echo "ANCAP computer help report"
    echo "Target: $TARGET"
    echo "OS: $OS_NAME"
    echo "Facts: $FACTS"
    echo "Cleanup candidates: ${#CLEAN_ITEMS[@]}"
    echo "Cleanup applied: $1"
  } >"$REPORT_FILE"
  cat "$REPORT_FILE"
}

upload_report() {
  local applied="$1"
  if [[ "$OFFLINE" -eq 1 || -z "$API" || -z "$TOKEN" ]]; then
    return 0
  fi
  local payload
  payload=$(cat <<EOF
{"target":"$TARGET","os_name":"$OS_NAME","facts":$FACTS,"check":{"source":"command"},"cleanup":{"candidates":${#CLEAN_ITEMS[@]},"applied":$applied,"confirm_phrase":"$CONFIRM"}}
EOF
)
  curl -fsSL -X POST "$API/computer-help/reports" \
    -H "Content-Type: application/json" \
    -H "X-Computer-Help-Token: $TOKEN" \
    -H "X-Computer-Help-Code: $CODE" \
    -d "$payload" >/dev/null || echo "Report upload skipped; local report is still available."
}

collect_facts
preview_cleanup
print_preview

APPLIED=false
if [[ "$CONFIRM" == "YES" ]]; then
  apply_cleanup
  APPLIED=true
  echo "Confirmed cleanup finished."
elif [[ -n "$CONFIRM" ]]; then
  echo "Cleanup was not applied. Confirmation phrase must be YES." >&2
  exit 3
fi

write_local_report "$APPLIED"
upload_report "$APPLIED"
