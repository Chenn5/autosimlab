#!/bin/bash
set -euo pipefail

# AutoSimLab mobile dashboard launcher
#
# Default:
#   ./launch_mobile_dashboard.command
#
# This starts one dashboard service for LAN/VPN access and prints mobile URLs like:
#   http://<current-lan-or-vpn-ip>:8787/mobile
#
# Optional environment variables for one-off overrides:
#   AUTOSIMLAB_MOBILE_PORT=8899 ./launch_mobile_dashboard.command
#   AUTOSIMLAB_MOBILE_BIND_HOST=192.168.50.155 ./launch_mobile_dashboard.command
#   AUTOSIMLAB_MOBILE_DISPLAY_HOST=192.168.50.155 ./launch_mobile_dashboard.command
#   AUTOSIMLAB_MOBILE_PRINT_ONLY=1 ./launch_mobile_dashboard.command
#
# Notes:
# - BIND_HOST controls which local interface the server listens on.
# - DISPLAY_HOST only changes the printed URL hint.
# - PRINT_ONLY=1 prints detected URLs without starting the server.

ROOT="$(cd "$(dirname "$0")" && pwd)"
cd "$ROOT"

PORT="${AUTOSIMLAB_MOBILE_PORT:-8787}"
BIND_HOST="${AUTOSIMLAB_MOBILE_BIND_HOST:-0.0.0.0}"
PRINT_ONLY="${AUTOSIMLAB_MOBILE_PRINT_ONLY:-0}"

is_private_ipv4() {
  local ip="$1"
  [[ "$ip" == 10.* ]] && return 0
  [[ "$ip" == 192.168.* ]] && return 0
  [[ "$ip" =~ ^172\.(1[6-9]|2[0-9]|3[0-1])\. ]] && return 0
  return 1
}

detect_private_ipv4() {
  local iface ip

  iface="$(route -n get default 2>/dev/null | awk '/interface:/{print $2; exit}')"
  if [[ -n "$iface" ]]; then
    ip="$(ipconfig getifaddr "$iface" 2>/dev/null || true)"
    if [[ -n "$ip" ]] && is_private_ipv4 "$ip"; then
      printf '%s\n' "$ip"
      return 0
    fi
  fi

  while read -r iface; do
    [[ -n "$iface" ]] || continue
    ip="$(ipconfig getifaddr "$iface" 2>/dev/null || true)"
    if [[ -n "$ip" ]] && is_private_ipv4 "$ip"; then
      printf '%s\n' "$ip"
      return 0
    fi
  done < <(ifconfig -l 2>/dev/null | tr ' ' '\n')

  return 1
}

DISPLAY_HOST="${AUTOSIMLAB_MOBILE_DISPLAY_HOST:-}"
if [[ -z "$DISPLAY_HOST" ]]; then
  DISPLAY_HOST="$(detect_private_ipv4 || true)"
fi

echo "AutoSimLab mobile dashboard"
echo "Bind host: $BIND_HOST"
echo "Port: $PORT"

if [[ -n "$DISPLAY_HOST" ]]; then
  echo "Current LAN/VPN IP: $DISPLAY_HOST"
  echo "Mobile URL: http://$DISPLAY_HOST:$PORT/mobile"
  echo "Runs URL: http://$DISPLAY_HOST:$PORT/mobile?tab=runs"
  echo "Submit URL: http://$DISPLAY_HOST:$PORT/mobile?tab=submit"
else
  echo "Current LAN/VPN IP: not auto-detected"
  echo "Mobile URL: http://<current-lan-or-vpn-ip>:$PORT/mobile"
fi

if [[ "$BIND_HOST" == "0.0.0.0" ]]; then
  echo "Tip: this binds all local interfaces, so if your LAN IP changes you usually only need to open the new IP on the same port/path."
fi

echo "Security: keep this behind trusted LAN/VPN only."

if [[ "$PRINT_ONLY" == "1" ]]; then
  exit 0
fi

exec ./scripts/autosimlab dashboard --host "$BIND_HOST" --port "$PORT" "$@"
