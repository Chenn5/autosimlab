#!/bin/bash
set -euo pipefail

# AutoSimLab remote-access dashboard launcher (Tailscale edition)
#
# Default:
#   ./AutoSimLab\ Remote\ Access.command
#
# This starts one dashboard service for Tailscale access and prints URLs like:
#   http://autosimlab-home:8787/mobile
# The service stays resident; if the page stops heartbeating for a while,
# AutoSimLab will close the VPN but keep the dashboard server running.
#
# Optional environment variables for one-off overrides:
#   AUTOSIMLAB_MOBILE_PORT=8899 ./AutoSimLab\ Remote\ Access.command
#   AUTOSIMLAB_TAILSCALE_HOST=autosimlab-home ./AutoSimLab\ Remote\ Access.command
#   AUTOSIMLAB_MOBILE_BIND_HOST=100.118.102.54 ./AutoSimLab\ Remote\ Access.command
#   AUTOSIMLAB_MOBILE_DISPLAY_HOST=autosimlab-home.ts.net ./AutoSimLab\ Remote\ Access.command
#   AUTOSIMLAB_MOBILE_IDLE_TIMEOUT=600 ./AutoSimLab\ Remote\ Access.command
#   AUTOSIMLAB_MOBILE_PRINT_ONLY=1 ./AutoSimLab\ Remote\ Access.command
#
# Notes:
# - By default the server binds to 100.118.102.54.
# - DISPLAY_HOST only changes the printed URL hint.
# - PRINT_ONLY=1 prints detected URLs without starting the server.

ROOT="$(cd "$(dirname "$0")" && pwd)"
cd "$ROOT"

VENV_PYTHON="$ROOT/.venv/bin/python"
CLI_SCRIPT="$ROOT/scripts/autosimlab"
NET_CLI_SCRIPT="$ROOT/scripts/autosimlab-net"
PORT="${AUTOSIMLAB_MOBILE_PORT:-8787}"
TAILSCALE_HOST="${AUTOSIMLAB_TAILSCALE_HOST:-autosimlab-home}"
DEFAULT_TAILSCALE_IP="100.118.102.54"
BIND_HOST="${AUTOSIMLAB_MOBILE_BIND_HOST:-$DEFAULT_TAILSCALE_IP}"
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
  tailscale status --json 2>/dev/null | "$VENV_PYTHON" -c '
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

if [[ -z "$DISPLAY_HOST" ]]; then
  DISPLAY_HOST="$TAILSCALE_HOST"
fi

TAILSCALE_IP="$(detect_tailscale_ipv4 || true)"
TAILSCALE_DNS_NAME="$(detect_tailscale_dns_name || true)"

echo "AutoSimLab remote access"
echo "Bind host: $BIND_HOST"
echo "Port: $PORT"
echo "Tailscale host: $DISPLAY_HOST"
echo "VPN idle timeout: ${IDLE_TIMEOUT}s"
echo "Terminal-close VPN delay: ${TERMINAL_EXIT_VPN_DELAY}s"
if [[ -n "$TAILSCALE_DNS_NAME" && "$TAILSCALE_DNS_NAME" != "$DISPLAY_HOST" ]]; then
  echo "MagicDNS host: $TAILSCALE_DNS_NAME"
fi
if [[ -n "$TAILSCALE_IP" ]]; then
  echo "Tailscale IPv4: $TAILSCALE_IP"
fi
if [[ -n "$TAILSCALE_IP" && "$TAILSCALE_IP" != "$BIND_HOST" ]]; then
  echo "Warning: current Tailscale IPv4 differs from bind host."
fi
echo "Dashboard URL: http://$DISPLAY_HOST:$PORT/"
echo "Mobile URL: http://$DISPLAY_HOST:$PORT/mobile"
echo "Runs URL: http://$DISPLAY_HOST:$PORT/mobile?tab=runs"
echo "Submit URL: http://$DISPLAY_HOST:$PORT/mobile?tab=submit"
if [[ -n "$TAILSCALE_DNS_NAME" && "$TAILSCALE_DNS_NAME" != "$DISPLAY_HOST" ]]; then
  echo "MagicDNS URL: http://$TAILSCALE_DNS_NAME:$PORT/mobile"
fi
if [[ -n "$TAILSCALE_IP" && "$TAILSCALE_IP" != "$DISPLAY_HOST" ]]; then
  echo "IP URL: http://$TAILSCALE_IP:$PORT/mobile"
fi
echo "Security: this launcher is intended for trusted Tailscale access."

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
