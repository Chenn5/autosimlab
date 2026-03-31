#!/bin/bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")" && pwd)"
cd "$ROOT"

PYTHON_BIN="$("$ROOT/scripts/container_python.sh")"
PORT="${AUTOSIMLAB_CONTAINER_DASHBOARD_PORT:-8878}"
TAILSCALE_HOST="${AUTOSIMLAB_TAILSCALE_HOST:-autosimlab-home}"
DISPLAY_HOST="${AUTOSIMLAB_CONTAINER_DISPLAY_HOST:-}"

if [[ -z "$DISPLAY_HOST" ]]; then
  DISPLAY_HOST="$TAILSCALE_HOST"
fi

command_exists() {
  command -v "$1" >/dev/null 2>&1
}

detect_tailscale_ipv4() {
  if ! command_exists tailscale; then
    return 1
  fi
  tailscale ip -4 2>/dev/null | awk 'NF { print; exit }'
}

detect_tailscale_dns_name() {
  if ! command_exists tailscale; then
    return 1
  fi
  tailscale status --json 2>/dev/null | "$PYTHON_BIN" -c '
import json
import sys

try:
    payload = json.load(sys.stdin)
except Exception:
    raise SystemExit(1)

name = (payload.get("Self", {}) or {}).get("DNSName", "").rstrip(".")
if not name:
    raise SystemExit(1)
print(name)
' 2>/dev/null
}

TAILSCALE_IP="$(detect_tailscale_ipv4 || true)"
TAILSCALE_DNS_NAME="$(detect_tailscale_dns_name || true)"

"$PYTHON_BIN" "$ROOT/scripts/autosimlab-container" up --dashboard-port "$PORT" "$@"
"$PYTHON_BIN" "$ROOT/scripts/autosimlab-container" ps --dashboard-port "$PORT" || true

echo "AutoSimLab container remote access"
echo "Port: $PORT"
echo "Dashboard URL: http://$DISPLAY_HOST:$PORT/"
echo "Mobile URL: http://$DISPLAY_HOST:$PORT/mobile"
echo "Runs URL: http://$DISPLAY_HOST:$PORT/mobile?tab=runs"
echo "Submit URL: http://$DISPLAY_HOST:$PORT/mobile?tab=submit"
echo "Local URL: http://127.0.0.1:$PORT/"
if [[ -n "$TAILSCALE_DNS_NAME" && "$TAILSCALE_DNS_NAME" != "$DISPLAY_HOST" ]]; then
  echo "MagicDNS URL: http://$TAILSCALE_DNS_NAME:$PORT/mobile"
fi
if [[ -n "$TAILSCALE_IP" && "$TAILSCALE_IP" != "$DISPLAY_HOST" ]]; then
  echo "IP URL: http://$TAILSCALE_IP:$PORT/mobile"
fi
echo "Browser auto-open: disabled"
echo "Security: this launcher is intended for trusted remote access such as Tailscale."
echo "Use ./Stop AutoSimLab Container.command to stop the container stack."
