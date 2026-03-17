#!/bin/bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")" && pwd)"
cd "$ROOT"

BUNDLE_PATH=""
SOURCE_REPO=""
PYTHON_CMD=""
RUN_DOCTOR=0
RESTART_WORKER=0
SKIP_PULL=0
WORKER_LABEL="com.chenn.autosimlab.worker"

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
  --bundle <path>
      Sync machine-local config from an autosimlab export bundle.

  --source-repo <path-or-rsync-source>
      Sync machine-local config from another autosimlab checkout.

  --python <python-executable>
      Pass a Python executable through to bootstrap if a venv needs to be created.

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

  ./update_mac.command --bundle ~/Desktop/autosimlab-migration-mac-20260317-103000.tar.gz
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

dirty_paths() {
  git status --porcelain
}

check_clean_worktree() {
  local dirty=""
  dirty="$(dirty_paths)"
  if [[ -n "$dirty" ]]; then
    printf '%s\n' "$dirty" >&2
    die "Working tree is not clean. Commit/stash your changes before one-click update. Machine-local YAML should live under ~/Library/Application Support/autosimlab/config/net."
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

run_bootstrap_refresh() {
  local args=("--yes" "--skip-ssh-import" "--skip-state-import")

  if [[ -n "$PYTHON_CMD" ]]; then
    args+=("--python" "$PYTHON_CMD")
  fi
  if [[ -n "$BUNDLE_PATH" ]]; then
    args+=("--bundle" "$BUNDLE_PATH")
  fi
  if [[ -n "$SOURCE_REPO" ]]; then
    args+=("--source-repo" "$SOURCE_REPO")
  fi
  if [[ "$RUN_DOCTOR" -eq 1 ]]; then
    args+=("--run-doctor")
  fi

  say "Refreshing virtualenv and editable install"
  "$ROOT/bootstrap_mac.command" "${args[@]}"
}

restart_worker() {
  local launchd_target="gui/$(id -u)/$WORKER_LABEL"
  local plist_path="$HOME/Library/LaunchAgents/$WORKER_LABEL.plist"

  if [[ ! -f "$plist_path" ]]; then
    warn "Worker plist not found at $plist_path; skipping restart."
    return 0
  fi

  say "Restarting launchd worker"
  launchctl kickstart -k "$launchd_target"
}

parse_args() {
  while [[ $# -gt 0 ]]; do
    case "$1" in
      --bundle)
        [[ $# -ge 2 ]] || die "--bundle requires a value"
        BUNDLE_PATH="$2"
        shift 2
        ;;
      --source-repo)
        [[ $# -ge 2 ]] || die "--source-repo requires a value"
        SOURCE_REPO="$2"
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

  run_bootstrap_refresh

  if [[ "$RESTART_WORKER" -eq 1 ]]; then
    restart_worker
  fi

  printf '\n'
  say "Update complete."
  printf '  Repo: %s\n' "$ROOT"
  if [[ -n "$BUNDLE_PATH" ]]; then
    printf '  Config sync bundle: %s\n' "$BUNDLE_PATH"
  elif [[ -n "$SOURCE_REPO" ]]; then
    printf '  Config sync source: %s\n' "$SOURCE_REPO"
  else
    printf '  Config sync: skipped\n'
  fi
  if [[ "$SKIP_PULL" -eq 1 ]]; then
    printf '  Git pull: skipped\n'
  else
    printf '  Git pull: completed\n'
  fi
  if [[ "$RESTART_WORKER" -eq 1 ]]; then
    printf '  Worker restart: requested\n'
  else
    printf '  Worker restart: skipped\n'
  fi
}

main "$@"
