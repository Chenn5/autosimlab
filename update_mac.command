#!/bin/bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")" && pwd)"
cd "$ROOT"

CONFIG_ARCHIVE=""
PYTHON_CMD=""
RUN_DOCTOR=0
RESTART_WORKER=0
SKIP_PULL=0
WORKER_LABEL="io.autosimlab.worker"
VENV_PYTHON="$ROOT/.venv/bin/python"
APP_SUPPORT_ROOT="$HOME/Library/Application Support/autosimlab"
LOCAL_RUNS_DIR="$APP_SUPPORT_ROOT/runs"
IMPORTED_RUNS_DIR="$APP_SUPPORT_ROOT/imported_runs"

say() {
  printf '[autosimlab-update] %s\n' "$*"
}

warn() {
  printf '[autosimlab-update] Warning: %s\n' "$*" >&2
}

die() {
  printf '[autosimlab-update] Error: %s\n' "$*" >&2
  exit 1
}

usage() {
  cat <<'EOF'
Usage: ./update_mac.command [options]

Options:
  --config-archive <path>
      Refresh machine-local config from an exported config archive.

  --python <python-executable>
      Pass a Python executable through to deploy if a venv needs to be created.

  --run-doctor
      Run autosimlab-net doctor after update.

  --restart-worker
      Restart the launchd worker after update if it is installed.

  --skip-pull
      Skip git fetch/pull and only refresh the local environment/config.

  -h, --help
      Show this help text.

Examples:
  ./update_mac.command

  ./update_mac.command --run-doctor --restart-worker

  ./update_mac.command --config-archive ~/Desktop/autosimlab-config-my-mac-20260317-120000.tar.gz
EOF
}

ensure_macos() {
  [[ "$(uname -s)" == "Darwin" ]] || die "This update script is intended for macOS."
}

command_exists() {
  command -v "$1" >/dev/null 2>&1
}

git_root() {
  git rev-parse --show-toplevel 2>/dev/null
}

tracking_branch() {
  git rev-parse --abbrev-ref --symbolic-full-name '@{u}' 2>/dev/null || true
}

check_clean_worktree() {
  local dirty=""
  dirty="$(git status --porcelain)"
  if [[ -n "$dirty" ]]; then
    printf '%s\n' "$dirty" >&2
    die "Working tree is not clean. Commit or stash changes before running one-click update."
  fi
}

pull_latest() {
  local upstream=""
  upstream="$(tracking_branch)"
  if [[ -z "$upstream" ]]; then
    warn "No upstream tracking branch configured; skipping git pull."
    return 0
  fi

  say "Fetching latest changes"
  git fetch --prune
  say "Pulling latest changes from $upstream"
  git pull --ff-only
}

run_deploy_refresh() {
  local -a args=()

  if [[ -n "$CONFIG_ARCHIVE" ]]; then
    args+=("--config-archive" "$CONFIG_ARCHIVE")
  fi
  if [[ -n "$PYTHON_CMD" ]]; then
    args+=("--python" "$PYTHON_CMD")
  fi
  if [[ "$RUN_DOCTOR" -eq 1 ]]; then
    args+=("--run-doctor")
  fi

  say "Refreshing local environment and Python dependencies"
  if (( ${#args[@]} > 0 )); then
    "$ROOT/deploy_mac.command" "${args[@]}"
  else
    "$ROOT/deploy_mac.command"
  fi
}

verify_runtime_environment() {
  [[ -x "$VENV_PYTHON" ]] || die "Expected runtime Python was not created: $VENV_PYTHON"

  say "Verifying runtime environment"
  "$VENV_PYTHON" - <<'PY' || die "Runtime verification failed. The local environment is missing required Python packages."
import importlib
import sys

required = [
    "autosimlab",
    "ase",
    "pymatgen",
    "yaml",
    "jinja2",
    "jsonschema",
]

missing = []
for name in required:
    try:
        importlib.import_module(name)
    except Exception as exc:
        missing.append(f"{name}: {exc}")

if missing:
    print("Missing or broken imports:")
    for item in missing:
        print(f"  - {item}")
    raise SystemExit(1)

print(f"Runtime Python: {sys.executable}")
print(f"Runtime version: {sys.version.split()[0]}")
PY
}

restart_worker_for_label() {
  local label="$1"
  local launchd_target="gui/$(id -u)/$label"
  local plist_path="$HOME/Library/LaunchAgents/$label.plist"

  if [[ ! -f "$plist_path" ]]; then
    return 1
  fi

  say "Restarting launchd worker: $label"
  launchctl kickstart -k "$launchd_target"
  return 0
}

legacy_worker_labels() {
  local launch_agents_dir="$HOME/Library/LaunchAgents"
  local candidate=""
  local label=""

  for candidate in "$launch_agents_dir"/*.autosimlab.worker.plist; do
    [[ -e "$candidate" ]] || continue
    label="$(basename "$candidate" .plist)"
    [[ "$label" != "$WORKER_LABEL" ]] || continue
    printf '%s\n' "$label"
  done
}

restart_worker() {
  local label=""

  if restart_worker_for_label "$WORKER_LABEL"; then
    return 0
  fi

  while IFS= read -r label; do
    [[ -n "$label" ]] || continue
    if restart_worker_for_label "$label"; then
      warn "Restarted legacy worker label $label. Reinstall with ./deploy_mac.command --install-worker to migrate to $WORKER_LABEL."
      return 0
    fi
  done < <(legacy_worker_labels)

  warn "Worker plist not found for label $WORKER_LABEL or any legacy *.autosimlab.worker plist; skipping restart."
}

parse_args() {
  while [[ $# -gt 0 ]]; do
    case "$1" in
      --config-archive)
        [[ $# -ge 2 ]] || die "--config-archive requires a value"
        CONFIG_ARCHIVE="$2"
        shift 2
        ;;
      --python)
        [[ $# -ge 2 ]] || die "--python requires a value"
        PYTHON_CMD="$2"
        shift 2
        ;;
      --run-doctor)
        RUN_DOCTOR=1
        shift
        ;;
      --restart-worker)
        RESTART_WORKER=1
        shift
        ;;
      --skip-pull)
        SKIP_PULL=1
        shift
        ;;
      -h|--help)
        usage
        exit 0
        ;;
      *)
        die "Unknown option: $1"
        ;;
    esac
  done
}

main() {
  parse_args "$@"
  ensure_macos
  command_exists git || die "git is required."

  if [[ "$(git_root)" != "$ROOT" ]]; then
    die "Run this script from the autosimlab git checkout root."
  fi

  if [[ "$SKIP_PULL" -eq 0 ]]; then
    check_clean_worktree
    pull_latest
  else
    say "Skipping git pull"
  fi

  run_deploy_refresh
  verify_runtime_environment

  if [[ "$RESTART_WORKER" -eq 1 ]]; then
    restart_worker
  fi

  printf '\n'
  say "Update complete."
  printf '  Repo: %s\n' "$ROOT"
  printf '  Local data root: %s\n' "$APP_SUPPORT_ROOT"
  printf '  Local runs: %s\n' "$LOCAL_RUNS_DIR"
  printf '  Imported runs: %s\n' "$IMPORTED_RUNS_DIR"
  if [[ "$SKIP_PULL" -eq 1 ]]; then
    printf '  Git pull: skipped\n'
  else
    printf '  Git pull: completed\n'
  fi
  printf '  Runtime Python: %s\n' "$VENV_PYTHON"
  printf '  Runtime verification: passed\n'
  if [[ -n "$CONFIG_ARCHIVE" ]]; then
    printf '  Config archive: %s\n' "$CONFIG_ARCHIVE"
  else
    printf '  Config archive: skipped\n'
  fi
  if [[ "$RESTART_WORKER" -eq 1 ]]; then
    printf '  Worker restart: requested\n'
  else
    printf '  Worker restart: skipped\n'
  fi
}

main "$@"
