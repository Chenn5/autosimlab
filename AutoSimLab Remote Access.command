#!/bin/bash
set -euo pipefail

# AutoSimLab remote-access dashboard launcher (local/LAN edition)
#
# Default:
#   ./AutoSimLab\ Remote\ Access.command
#
# This starts one dashboard service for local/LAN access and prints URLs like:
#   http://127.0.0.1:8787/mobile
# The service stays resident; if the page stops heartbeating for a while,
# AutoSimLab will close the VPN but keep the dashboard server running.
#
# Optional environment variables for one-off overrides:
#   AUTOSIMLAB_MOBILE_PORT=8899 ./AutoSimLab\ Remote\ Access.command
#   AUTOSIMLAB_MOBILE_BIND_HOST=0.0.0.0 ./AutoSimLab\ Remote\ Access.command
#   AUTOSIMLAB_MOBILE_DISPLAY_HOST=192.168.1.8 ./AutoSimLab\ Remote\ Access.command
#   AUTOSIMLAB_MOBILE_IDLE_TIMEOUT=600 ./AutoSimLab\ Remote\ Access.command
#   AUTOSIMLAB_MOBILE_PRINT_ONLY=1 ./AutoSimLab\ Remote\ Access.command
#
# Notes:
# - By default the server binds to 0.0.0.0 so both localhost and LAN IP can reach it.
# - DISPLAY_HOST only changes the printed URL hint.
# - PRINT_ONLY=1 prints detected URLs without starting the server.

ROOT="$(cd "$(dirname "$0")" && pwd)"
cd "$ROOT"

VENV_PYTHON="$ROOT/.venv/bin/python"
CLI_SCRIPT="$ROOT/scripts/autosimlab"
NET_CLI_SCRIPT="$ROOT/scripts/autosimlab-net"
PORT="${AUTOSIMLAB_MOBILE_PORT:-8787}"
BIND_HOST="${AUTOSIMLAB_MOBILE_BIND_HOST:-0.0.0.0}"
PRINT_ONLY="${AUTOSIMLAB_MOBILE_PRINT_ONLY:-0}"
DISPLAY_HOST="${AUTOSIMLAB_MOBILE_DISPLAY_HOST:-}"
IDLE_TIMEOUT="${AUTOSIMLAB_MOBILE_IDLE_TIMEOUT:-600}"
TERMINAL_EXIT_VPN_DELAY="${AUTOSIMLAB_TERMINAL_EXIT_VPN_DELAY:-5}"
CHILD_PID=""
VPN_CLEANUP_SCHEDULED=0

if [[ ! -x "$VENV_PYTHON" ]]; then
  echo "AutoSimLab virtualenv not found at: $VENV_PYTHON" >&2
  echo "Run ./deploy_mac.command first." >&2
  exit 1
fi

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
  "$VENV_PYTHON" - <<'PY' 2>/dev/null || true
import socket

sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
try:
    sock.connect(("8.8.8.8", 80))
    print(sock.getsockname()[0])
finally:
    sock.close()
PY
}

if [[ -z "$DISPLAY_HOST" ]]; then
  DISPLAY_HOST="127.0.0.1"
fi

LAN_IP="$(detect_lan_ipv4 || true)"

echo "AutoSimLab remote access"
echo "Bind host: $BIND_HOST"
echo "Port: $PORT"
echo "VPN idle timeout: ${IDLE_TIMEOUT}s"
echo "Terminal-close VPN delay: ${TERMINAL_EXIT_VPN_DELAY}s"
echo "Local URL: http://127.0.0.1:$PORT/"
echo "Dashboard URL: http://$DISPLAY_HOST:$PORT/"
echo "Mobile URL: http://$DISPLAY_HOST:$PORT/mobile"
echo "Runs URL: http://$DISPLAY_HOST:$PORT/mobile?tab=runs"
echo "Submit URL: http://$DISPLAY_HOST:$PORT/mobile?tab=submit"
if [[ -n "$LAN_IP" && "$LAN_IP" != "127.0.0.1" ]]; then
  echo "LAN URL: http://$LAN_IP:$PORT/"
  echo "LAN Mobile URL: http://$LAN_IP:$PORT/mobile"
fi
echo "Security: this launcher is intended for trusted local or LAN access."

if [[ "$PRINT_ONLY" == "1" ]]; then
  exit 0
fi

schedule_terminal_exit_vpn_cleanup() {
  local cleanup_cmd=""

  if [[ "$VPN_CLEANUP_SCHEDULED" -eq 1 ]]; then
    return
  fi
  if [[ ! -x "$NET_CLI_SCRIPT" ]]; then
    return
  fi
  VPN_CLEANUP_SCHEDULED=1
  printf -v cleanup_cmd 'sleep %q; %q %q down >/dev/null 2>&1 || true' \
    "$TERMINAL_EXIT_VPN_DELAY" \
    "$VENV_PYTHON" \
    "$NET_CLI_SCRIPT"
  nohup /bin/bash -lc "$cleanup_cmd" >/dev/null 2>&1 &
}

on_launcher_exit() {
  schedule_terminal_exit_vpn_cleanup
}

forward_signal_to_child() {
  local signal_name="$1"
  if [[ -n "$CHILD_PID" ]]; then
    kill "-${signal_name}" "$CHILD_PID" >/dev/null 2>&1 || true
  fi
}

on_launcher_signal() {
  local signal_name="$1"
  forward_signal_to_child "$signal_name"
  exit 0
}

trap on_launcher_exit EXIT
trap 'on_launcher_signal HUP' HUP
trap 'on_launcher_signal INT' INT
trap 'on_launcher_signal TERM' TERM

"$VENV_PYTHON" "$CLI_SCRIPT" dashboard-session \
  --host "$BIND_HOST" \
  --port "$PORT" \
  --close-vpn-on-idle \
  --keep-running-on-idle \
  --heartbeat-timeout "$IDLE_TIMEOUT" \
  --disconnect-grace "$IDLE_TIMEOUT" \
  "$@" &
CHILD_PID=$!
set +e
wait "$CHILD_PID"
EXIT_CODE=$?
set -e
CHILD_PID=""
exit "$EXIT_CODE"
