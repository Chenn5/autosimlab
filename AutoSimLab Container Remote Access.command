#!/bin/bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")" && pwd)"
cd "$ROOT"

PYTHON_BIN="$("$ROOT/scripts/container_python.sh")"
PORT="${AUTOSIMLAB_CONTAINER_DASHBOARD_PORT:-8878}"
DISPLAY_HOST="${AUTOSIMLAB_CONTAINER_DISPLAY_HOST:-}"

command_exists() {
  command -v "$1" >/dev/null 2>&1
}

detect_default_interface() {
  route -n get default 2>/dev/null | awk '/interface:/{print $2; exit}'
}

detect_lan_ipv4() {
  local iface=""
  iface="$(detect_default_interface)"
  if [[ -n "$iface" ]] && command_exists ipconfig; then
    ipconfig getifaddr "$iface" 2>/dev/null | awk 'NF { print; exit }'
    return 0
  fi
  "$PYTHON_BIN" - <<'PY' 2>/dev/null || true
import socket

sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
try:
    sock.connect(("8.8.8.8", 80))
    print(sock.getsockname()[0])
finally:
    sock.close()
PY
}

LAN_IP="$(detect_lan_ipv4 || true)"

if [[ -z "$DISPLAY_HOST" ]]; then
  if [[ -n "$LAN_IP" ]]; then
    DISPLAY_HOST="$LAN_IP"
  else
    DISPLAY_HOST="127.0.0.1"
  fi
fi

"$PYTHON_BIN" "$ROOT/scripts/autosimlab-container" up --dashboard-port "$PORT" "$@"
"$PYTHON_BIN" "$ROOT/scripts/autosimlab-container" ps --dashboard-port "$PORT" || true

echo "AutoSimLab container remote access"
echo "Port: $PORT"
echo "Local URL: http://127.0.0.1:$PORT/"
echo "Dashboard URL: http://$DISPLAY_HOST:$PORT/"
echo "Mobile URL: http://$DISPLAY_HOST:$PORT/mobile"
echo "Runs URL: http://$DISPLAY_HOST:$PORT/mobile?tab=runs"
echo "Submit URL: http://$DISPLAY_HOST:$PORT/mobile?tab=submit"
if [[ -n "$LAN_IP" && "$LAN_IP" != "$DISPLAY_HOST" ]]; then
  echo "LAN URL: http://$LAN_IP:$PORT/"
  echo "LAN Mobile URL: http://$LAN_IP:$PORT/mobile"
fi
echo "Browser auto-open: disabled"
echo "Security: this launcher is intended for trusted local or LAN access."
echo "Use ./Stop AutoSimLab Container.command to stop the container stack."
