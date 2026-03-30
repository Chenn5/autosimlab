#!/bin/bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")" && pwd)"
VENV_PYTHON="$ROOT/.venv/bin/python"
NET_CLI_SCRIPT="$ROOT/scripts/autosimlab-net"
WORKER_LABEL="io.autosimlab.worker"
LAUNCHD_DOMAIN="gui/$(id -u)"
STOPPED_ANY=0

say() {
  printf '%s\n' "$*"
}

collect_pids_for_needle() {
  local needle="$1"
  ps -axo pid=,command= | awk -v needle="$needle" '$2 != "awk" && index($0, needle) { print $1 }'
}

collect_pids_for_autosimlab_subcommand() {
  local subcommand="$1"
  ps -axo pid=,command= | awk -v script="$ROOT/scripts/autosimlab" -v subcommand="$subcommand" '
    $2 == "awk" { next }
    {
      needle = script " " subcommand
      pos = index($0, needle)
      if (!pos) {
        next
      }
      next_char = substr($0, pos + length(needle), 1)
      if (next_char == "" || next_char == " ") {
        print $1
      }
    }
  '
}

stop_matching_processes() {
  local label="$1"
  local collector="$2"
  local needle="$3"
  local -a pids=()
  local pid=""
  local -a remaining=()

  while IFS= read -r pid; do
    [[ -n "$pid" ]] || continue
    pids+=("$pid")
  done < <("$collector" "$needle")

  if (( ${#pids[@]} == 0 )); then
    return 0
  fi

  STOPPED_ANY=1
  say "Stopping $label: ${pids[*]}"
  kill "${pids[@]}" >/dev/null 2>&1 || true
  sleep 1

  for pid in "${pids[@]}"; do
    if kill -0 "$pid" >/dev/null 2>&1; then
      remaining+=("$pid")
    fi
  done

  if (( ${#remaining[@]} > 0 )); then
    say "Force stopping $label: ${remaining[*]}"
    kill -9 "${remaining[@]}" >/dev/null 2>&1 || true
  fi
}

stop_launchd_worker() {
  local launch_agents_dir="$HOME/Library/LaunchAgents"
  local candidate=""
  local label=""
  local plist_path=""

  if ! command -v launchctl >/dev/null 2>&1; then
    return 0
  fi

  for label in "$WORKER_LABEL"; do
    if ! launchctl print "$LAUNCHD_DOMAIN/$label" >/dev/null 2>&1; then
      continue
    fi

    plist_path="$HOME/Library/LaunchAgents/$label.plist"
    STOPPED_ANY=1
    say "Stopping launchd worker: $label"
    if [[ -f "$plist_path" ]]; then
      launchctl bootout "$LAUNCHD_DOMAIN" "$plist_path" >/dev/null 2>&1 || true
    else
      launchctl bootout "$LAUNCHD_DOMAIN/$label" >/dev/null 2>&1 || true
    fi
  done

  for candidate in "$launch_agents_dir"/*.autosimlab.worker.plist; do
    [[ -e "$candidate" ]] || continue
    label="$(basename "$candidate" .plist)"
    [[ "$label" != "$WORKER_LABEL" ]] || continue
    if ! launchctl print "$LAUNCHD_DOMAIN/$label" >/dev/null 2>&1; then
      continue
    fi

    STOPPED_ANY=1
    say "Stopping legacy launchd worker: $label"
    launchctl bootout "$LAUNCHD_DOMAIN" "$candidate" >/dev/null 2>&1 || true
  done
}

stop_pending_network_cleanup() {
  stop_matching_processes "pending network cleanup" collect_pids_for_needle "$ROOT/scripts/autosimlab-net down"
}

shutdown_network() {
  local python_bin=""
  local output=""
  local status=0

  if [[ -x "$VENV_PYTHON" ]]; then
    python_bin="$VENV_PYTHON"
  elif command -v python3 >/dev/null 2>&1; then
    python_bin="$(command -v python3)"
  else
    say "Skipping VPN shutdown: no Python interpreter available."
    return 0
  fi

  if [[ ! -f "$NET_CLI_SCRIPT" ]]; then
    say "Skipping VPN shutdown: autosimlab-net script not found."
    return 0
  fi

  say "Closing AutoSimLab VPN/network session"
  set +e
  output="$("$python_bin" "$NET_CLI_SCRIPT" down 2>&1)"
  status=$?
  set -e

  if [[ -n "$output" ]]; then
    printf '%s\n' "$output"
    STOPPED_ANY=1
  fi

  if (( status == 0 )); then
    if [[ -z "$output" ]]; then
      say "No configured VPN backends reported shutdown actions."
    else
      say "AutoSimLab VPN/network shutdown complete."
    fi
    return 0
  fi

  say "AutoSimLab VPN/network shutdown reported an error (exit $status)."
  return 0
}

say "Stopping AutoSimLab processes for checkout: $ROOT"

stop_launchd_worker
stop_matching_processes "worker" collect_pids_for_autosimlab_subcommand "worker"
stop_matching_processes "dashboard-session" collect_pids_for_autosimlab_subcommand "dashboard-session"
stop_matching_processes "dashboard" collect_pids_for_autosimlab_subcommand "dashboard"
stop_matching_processes "local launcher" collect_pids_for_needle "$ROOT/AutoSimLab Local Testing.command"
stop_matching_processes "remote launcher" collect_pids_for_needle "$ROOT/AutoSimLab Remote Access.command"
sleep 1
stop_pending_network_cleanup
shutdown_network

if (( STOPPED_ANY == 0 )); then
  say "No AutoSimLab processes found for this checkout."
else
  say "AutoSimLab stop complete."
fi
