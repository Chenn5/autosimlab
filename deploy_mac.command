#!/bin/bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")" && pwd)"
cd "$ROOT"

CONFIG_ARCHIVE=""
PYTHON_CMD=""
INSTALL_WORKER=0
RUN_DOCTOR=0
WORKER_INTERVAL="60"
WORKER_LABEL="io.autosimlab.worker"
BACKUP_ROOT=""
ARCHIVE_TEMP_DIR=""

VENV_DIR="$ROOT/.venv"
VENV_PYTHON="$VENV_DIR/bin/python"
APP_SUPPORT_ROOT="$HOME/Library/Application Support/autosimlab"
LOCAL_CONFIG_DIR="$APP_SUPPORT_ROOT/config/net"
LOCAL_RUNS_DIR="$APP_SUPPORT_ROOT/runs"
IMPORTED_RUNS_DIR="$APP_SUPPORT_ROOT/imported_runs"
LOG_DIR="$HOME/Library/Logs/autosimlab"

say() {
  printf '[autosimlab-deploy] %s\n' "$*"
}

warn() {
  printf '[autosimlab-deploy] Warning: %s\n' "$*" >&2
}

die() {
  printf '[autosimlab-deploy] Error: %s\n' "$*" >&2
  exit 1
}

usage() {
  cat <<'EOF'
Usage: ./deploy_mac.command [options]

Options:
  --config-archive <path>
      Import machine-local config from a config archive (.tar.gz) or extracted directory.

  --python <python-executable>
      Use a specific Python executable. It must be Python 3.12+.

  --install-worker
      Install or refresh the launchd background worker for this checkout.

  --worker-interval <seconds>
      Poll interval for the launchd worker. Default: 60.

  --run-doctor
      Run autosimlab-net doctor after deployment.

  -h, --help
      Show this help text.

Examples:
  ./deploy_mac.command

  ./deploy_mac.command \
    --config-archive ~/Desktop/autosimlab-config-my-mac-20260317-120000.tar.gz \
    --install-worker \
    --run-doctor
EOF
}

cleanup() {
  if [[ -n "$ARCHIVE_TEMP_DIR" && -d "$ARCHIVE_TEMP_DIR" ]]; then
    rm -rf "$ARCHIVE_TEMP_DIR"
  fi
}

ensure_macos() {
  [[ "$(uname -s)" == "Darwin" ]] || die "This deployment script is intended for macOS."
}

command_exists() {
  command -v "$1" >/dev/null 2>&1
}

validate_python() {
  local candidate="$1"
  "$candidate" -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 12) else 1)' >/dev/null 2>&1
}

choose_python() {
  if [[ -n "$PYTHON_CMD" ]]; then
    validate_python "$PYTHON_CMD" || die "Python executable is not 3.12+: $PYTHON_CMD"
    printf '%s' "$PYTHON_CMD"
    return 0
  fi

  if command_exists python3.12 && validate_python python3.12; then
    printf '%s' "python3.12"
    return 0
  fi

  if command_exists python3 && validate_python python3; then
    printf '%s' "python3"
    return 0
  fi

  if ! command_exists brew; then
    die "Python 3.12+ was not found and Homebrew is unavailable. Install Python 3.12 first or rerun with --python <path>."
  fi

  say "Python 3.12 not found. Installing python@3.12 with Homebrew..."
  brew install python@3.12

  if command_exists python3.12 && validate_python python3.12; then
    printf '%s' "python3.12"
    return 0
  fi
  if [[ -x /opt/homebrew/bin/python3.12 ]] && validate_python /opt/homebrew/bin/python3.12; then
    printf '%s' "/opt/homebrew/bin/python3.12"
    return 0
  fi
  if [[ -x /usr/local/bin/python3.12 ]] && validate_python /usr/local/bin/python3.12; then
    printf '%s' "/usr/local/bin/python3.12"
    return 0
  fi

  die "Unable to find a working Python 3.12+ after Homebrew install."
}

check_dependencies() {
  command_exists git || warn "git is not in PATH; code updates will need manual attention."
  command_exists ssh || warn "ssh is not in PATH; HPC connectivity checks may fail."
  command_exists rsync || die "rsync is required."
  command_exists tar || die "tar is required."
  command_exists launchctl || warn "launchctl is not available; worker install will be skipped."
}

ensure_app_support_layout() {
  mkdir -p "$APP_SUPPORT_ROOT" "$LOCAL_CONFIG_DIR" "$LOCAL_RUNS_DIR" "$IMPORTED_RUNS_DIR" "$LOG_DIR"
  say "Ensured App Support layout under $APP_SUPPORT_ROOT"
}

ensure_backup_root() {
  if [[ -z "$BACKUP_ROOT" ]]; then
    BACKUP_ROOT="$ROOT/runtime/deploy-backups/$(date +%Y%m%d-%H%M%S)"
    mkdir -p "$BACKUP_ROOT"
  fi
}

backup_dir_if_exists() {
  local source_dir="$1"
  local relative_dest="$2"

  if [[ -d "$source_dir" ]]; then
    ensure_backup_root
    mkdir -p "$BACKUP_ROOT/$relative_dest"
    rsync -a "$source_dir/" "$BACKUP_ROOT/$relative_dest/"
    say "Backed up $source_dir -> $BACKUP_ROOT/$relative_dest"
  fi
}

ensure_venv() {
  local base_python="$1"

  if [[ -x "$VENV_PYTHON" ]] && validate_python "$VENV_PYTHON"; then
    say "Reusing virtual environment at $VENV_DIR"
    return 0
  fi

  say "Creating virtual environment at $VENV_DIR"
  "$base_python" -m venv "$VENV_DIR"
}

install_project() {
  say "Upgrading pip"
  "$VENV_PYTHON" -m pip install --upgrade pip
  say "Installing autosimlab in editable mode"
  "$VENV_PYTHON" -m pip install -e "$ROOT"
}

refresh_launcher_apps() {
  local app_name=""
  local app_path=""
  local root_file=""
  local launcher_path=""

  for app_name in "AutoSimLab Local Testing.app" "AutoSimLab Remote Access.app"; do
    app_path="$ROOT/$app_name"
    root_file="$app_path/Contents/Resources/autosimlab-root.txt"
    launcher_path="$app_path/Contents/MacOS/launcher"

    if [[ ! -d "$app_path" ]]; then
      warn "Launcher app not found in repo: $app_name"
      continue
    fi

    mkdir -p "$(dirname "$root_file")"
    printf '%s\n' "$ROOT" > "$root_file"

    if [[ -f "$launcher_path" ]]; then
      chmod +x "$launcher_path"
    fi

    touch "$app_path"
    say "Refreshed launcher app for this checkout: $app_name"
  done
}

resolve_config_source_dir() {
  local source_path="$1"
  local root=""

  if [[ -d "$source_path" ]]; then
    root="$(cd "$source_path" && pwd)"
  elif [[ -f "$source_path" ]]; then
    ARCHIVE_TEMP_DIR="$(mktemp -d "${TMPDIR:-/tmp}/autosimlab-config.XXXXXX")"
    tar -xzf "$source_path" -C "$ARCHIVE_TEMP_DIR"
    root="$ARCHIVE_TEMP_DIR"
  else
    die "Config archive not found: $source_path"
  fi

  if [[ -d "$root/config/net" ]]; then
    printf '%s' "$root/config/net"
    return 0
  fi

  if [[ -d "$root/autosimlab-config/config/net" ]]; then
    printf '%s' "$root/autosimlab-config/config/net"
    return 0
  fi

  die "Could not find config/net in archive: $source_path"
}

import_config_archive() {
  local source_dir=""
  local filename=""

  [[ -n "$CONFIG_ARCHIVE" ]] || return 0

  source_dir="$(resolve_config_source_dir "$CONFIG_ARCHIVE")"
  mkdir -p "$LOCAL_CONFIG_DIR"
  backup_dir_if_exists "$LOCAL_CONFIG_DIR" "app-support/config/net"

  for filename in profiles.yaml targets.yaml monitoring.yaml; do
    [[ -f "$source_dir/$filename" ]] || die "Missing $filename in config archive."
    rsync -a "$source_dir/$filename" "$LOCAL_CONFIG_DIR/$filename"
  done

  say "Imported machine-local config into $LOCAL_CONFIG_DIR"
}

write_worker_plist() {
  local plist_path="$1"
  local log_dir="$LOG_DIR"

  mkdir -p "$(dirname "$plist_path")" "$log_dir"
  cat >"$plist_path" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
  <dict>
    <key>Label</key>
    <string>$WORKER_LABEL</string>

    <key>ProgramArguments</key>
    <array>
      <string>$VENV_PYTHON</string>
      <string>$ROOT/scripts/autosimlab</string>
      <string>worker</string>
      <string>--interval</string>
      <string>$WORKER_INTERVAL</string>
    </array>

    <key>WorkingDirectory</key>
    <string>$ROOT</string>

    <key>RunAtLoad</key>
    <true/>

    <key>KeepAlive</key>
    <true/>

    <key>StandardOutPath</key>
    <string>$log_dir/worker.stdout.log</string>

    <key>StandardErrorPath</key>
    <string>$log_dir/worker.stderr.log</string>
  </dict>
</plist>
EOF
}

cleanup_legacy_worker_installations() {
  local launchd_target="gui/$(id -u)"
  local launch_agents_dir="$HOME/Library/LaunchAgents"
  local candidate=""
  local label=""
  local plist_path=""

  command_exists launchctl || return 0

  for candidate in "$launch_agents_dir"/*.autosimlab.worker.plist; do
    [[ -e "$candidate" ]] || continue
    label="$(basename "$candidate" .plist)"
    [[ "$label" != "$WORKER_LABEL" ]] || continue
    plist_path="$candidate"

    if launchctl print "$launchd_target/$label" >/dev/null 2>&1; then
      if [[ -f "$plist_path" ]]; then
        launchctl bootout "$launchd_target" "$plist_path" >/dev/null 2>&1 || true
      else
        launchctl bootout "$launchd_target/$label" >/dev/null 2>&1 || true
      fi
    fi

    if [[ -f "$plist_path" ]]; then
      rm -f "$plist_path"
      say "Removed legacy launchd worker: $plist_path"
    fi
  done
}

install_worker() {
  local plist_path="$HOME/Library/LaunchAgents/$WORKER_LABEL.plist"
  local launchd_target="gui/$(id -u)"

  command_exists launchctl || die "launchctl is not available; cannot install worker."
  cleanup_legacy_worker_installations
  write_worker_plist "$plist_path"

  if launchctl print "$launchd_target/$WORKER_LABEL" >/dev/null 2>&1; then
    launchctl bootout "$launchd_target" "$plist_path" >/dev/null 2>&1 || true
  fi

  if launchctl bootstrap "$launchd_target" "$plist_path" >/dev/null 2>&1; then
    launchctl enable "$launchd_target/$WORKER_LABEL" >/dev/null 2>&1 || true
    launchctl kickstart -k "$launchd_target/$WORKER_LABEL" >/dev/null 2>&1 || true
  else
    warn "launchctl bootstrap failed; trying load fallback"
    launchctl unload -w "$plist_path" >/dev/null 2>&1 || true
    launchctl load -w "$plist_path"
  fi

  say "Installed launchd worker: $plist_path"
}

run_smoke_checks() {
  say "Running CLI smoke checks"
  "$VENV_PYTHON" "$ROOT/scripts/autosimlab" --help >/dev/null
  "$VENV_PYTHON" "$ROOT/scripts/autosimlab-net" --help >/dev/null

  if [[ "$RUN_DOCTOR" -eq 1 ]]; then
    say "Running autosimlab-net doctor"
    if ! "$VENV_PYTHON" "$ROOT/scripts/autosimlab-net" doctor; then
      warn "autosimlab-net doctor reported issues. Review machine-local config, SSH aliases, and VPN app paths."
    fi
  fi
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
      --install-worker)
        INSTALL_WORKER=1
        shift
        ;;
      --worker-interval)
        [[ $# -ge 2 ]] || die "--worker-interval requires a value"
        WORKER_INTERVAL="$2"
        shift 2
        ;;
      --run-doctor)
        RUN_DOCTOR=1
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
  local base_python=""

  trap cleanup EXIT
  parse_args "$@"
  ensure_macos
  check_dependencies

  base_python="$(choose_python)"
  say "Using Python: $base_python"
  ensure_app_support_layout
  ensure_venv "$base_python"
  install_project
  refresh_launcher_apps
  import_config_archive

  if [[ ! -d "$LOCAL_CONFIG_DIR" ]]; then
    warn "No machine-local config found at $LOCAL_CONFIG_DIR. The repo sample config is not intended for real clusters."
  fi

  if [[ "$INSTALL_WORKER" -eq 1 ]]; then
    install_worker
  fi

  run_smoke_checks

  printf '\n'
  say "Deployment complete."
  printf '  Repo: %s\n' "$ROOT"
  printf '  Local data root: %s\n' "$APP_SUPPORT_ROOT"
  printf '  Local runs: %s\n' "$LOCAL_RUNS_DIR"
  printf '  Imported runs: %s\n' "$IMPORTED_RUNS_DIR"
  printf '  Venv: %s\n' "$VENV_DIR"
  printf '  Local config: %s\n' "$LOCAL_CONFIG_DIR"
  if [[ -n "$CONFIG_ARCHIVE" ]]; then
    printf '  Imported archive: %s\n' "$CONFIG_ARCHIVE"
  else
    printf '  Imported archive: skipped\n'
  fi
  if [[ "$INSTALL_WORKER" -eq 1 ]]; then
    printf '  Worker: installed (%ss interval)\n' "$WORKER_INTERVAL"
  else
    printf '  Worker: skipped\n'
  fi
  if [[ -n "$BACKUP_ROOT" ]]; then
    printf '  Backups: %s\n' "$BACKUP_ROOT"
  fi

  printf '\nNext steps:\n'
  printf '  source "%s/bin/activate"\n' "$VENV_DIR"
  printf '  open "%s"\n' "$APP_SUPPORT_ROOT"
  printf '  python scripts/autosimlab-net doctor\n'
  printf '  python scripts/autosimlab dashboard-session --open\n'
  printf '  ./AutoSimLab\\ Local\\ Testing.command\n'
  printf '  ./AutoSimLab\\ Remote\\ Access.command\n'
  printf '  Drag the refreshed .app launchers into Applications if you want Finder app icons there.\n'
}

main "$@"
