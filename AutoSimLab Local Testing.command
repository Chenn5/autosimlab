#!/bin/bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")" && pwd)"
cd "$ROOT"

VENV_PYTHON="$ROOT/.venv/bin/python"
CLI_SCRIPT="$ROOT/scripts/autosimlab"
NET_CLI_SCRIPT="$ROOT/scripts/autosimlab-net"
IDLE_TIMEOUT="${AUTOSIMLAB_DASHBOARD_IDLE_TIMEOUT:-600}"
TERMINAL_EXIT_VPN_DELAY="${AUTOSIMLAB_TERMINAL_EXIT_VPN_DELAY:-5}"
CHILD_PID=""
VPN_CLEANUP_SCHEDULED=0

if [[ ! -x "$VENV_PYTHON" ]]; then
  echo "AutoSimLab virtualenv not found at: $VENV_PYTHON" >&2
  echo "Run ./deploy_mac.command first." >&2
  exit 1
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
  --open \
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
