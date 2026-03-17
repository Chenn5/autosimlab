#!/bin/bash
set -euo pipefail

# AutoSimLab mobile dashboard launcher (Tailscale edition)
#
# Default:
#   ./launch_mobile_dashboard.command
#
# This starts one dashboard service for Tailscale access and prints mobile URLs like:
#   http://autosimlab-home:8787/mobile
#
# Optional environment variables for one-off overrides:
#   AUTOSIMLAB_MOBILE_PORT=8899 ./launch_mobile_dashboard.command
#   AUTOSIMLAB_TAILSCALE_HOST=autosimlab-home ./launch_mobile_dashboard.command
#   AUTOSIMLAB_MOBILE_BIND_HOST=100.x.y.z ./launch_mobile_dashboard.command
#   AUTOSIMLAB_MOBILE_DISPLAY_HOST=autosimlab-home.ts.net ./launch_mobile_dashboard.command
#   AUTOSIMLAB_MOBILE_PRINT_ONLY=1 ./launch_mobile_dashboard.command
#
# Notes:
# - By default the server binds to the current Tailscale IPv4.
# - DISPLAY_HOST only changes the printed URL hint.
# - PRINT_ONLY=1 prints detected URLs without starting the server.

ROOT="$(cd "$(dirname "$0")" && pwd)"
cd "$ROOT"

VENV_PYTHON="$ROOT/.venv/bin/python"
CLI_SCRIPT="$ROOT/scripts/autosimlab"
PORT="${AUTOSIMLAB_MOBILE_PORT:-8787}"
TAILSCALE_HOST="${AUTOSIMLAB_TAILSCALE_HOST:-autosimlab-home}"
BIND_HOST="${AUTOSIMLAB_MOBILE_BIND_HOST:-}"
PRINT_ONLY="${AUTOSIMLAB_MOBILE_PRINT_ONLY:-0}"
DISPLAY_HOST="${AUTOSIMLAB_MOBILE_DISPLAY_HOST:-}"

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

if [[ -z "$BIND_HOST" ]]; then
  if [[ -n "$TAILSCALE_IP" ]]; then
    BIND_HOST="$TAILSCALE_IP"
  else
    echo "Could not detect a Tailscale IPv4 address." >&2
    echo "Start Tailscale first, or rerun with AUTOSIMLAB_MOBILE_BIND_HOST=<tailscale-ip>." >&2
    exit 1
  fi
fi

echo "AutoSimLab mobile dashboard"
echo "Bind host: $BIND_HOST"
echo "Port: $PORT"
echo "Tailscale host: $DISPLAY_HOST"
if [[ -n "$TAILSCALE_DNS_NAME" && "$TAILSCALE_DNS_NAME" != "$DISPLAY_HOST" ]]; then
  echo "MagicDNS host: $TAILSCALE_DNS_NAME"
fi
if [[ -n "$TAILSCALE_IP" ]]; then
  echo "Tailscale IPv4: $TAILSCALE_IP"
fi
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

exec "$VENV_PYTHON" "$CLI_SCRIPT" dashboard --host "$BIND_HOST" --port "$PORT" "$@"
