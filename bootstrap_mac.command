#!/bin/bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")" && pwd)"
cd "$ROOT"

YES=0
INSTALL_WORKER=0
RUN_DOCTOR=0
COPY_SSH=1
COPY_STATE=1
SOURCE_HOME=""
SOURCE_REPO=""
BUNDLE_PATH=""
BUNDLE_ROOT=""
BUNDLE_TEMP_DIR=""
PYTHON_CMD=""
WORKER_INTERVAL="60"
WORKER_LABEL="com.chenn.autosimlab.worker"
BACKUP_ROOT=""

VENV_DIR="$ROOT/.venv"
VENV_PYTHON="$VENV_DIR/bin/python"
LOCAL_CONFIG_DIR="$HOME/Library/Application Support/autosimlab/config/net"

say() {
  printf '[autosimlab-bootstrap] %s\n' "$*"
}

warn() {
  printf '[autosimlab-bootstrap] Warning: %s\n' "$*" >&2
}

die() {
  printf '[autosimlab-bootstrap] Error: %s\n' "$*" >&2
  exit 1
}

usage() {
  cat <<'EOF'
Usage: ./bootstrap_mac.command [options]

Options:
  --bundle <path>
      Import from an autosimlab export bundle (.tar.gz) or extracted bundle directory.

  --source-home <path-or-rsync-source>
      Import ~/.ssh and autosimlab app state from another Mac or home directory.
      Example: chenn@old-mac.local:/Users/chenn

  --source-repo <path-or-rsync-source>
      Import config/net/*.yaml from another autosimlab checkout.
      Example: chenn@old-mac.local:/Users/chenn/Document2/autosimlab

  --python <python-executable>
      Use a specific Python executable. It must be Python 3.12+.

  --install-worker
      Install the launchd background worker for this checkout.

  --worker-interval <seconds>
      Poll interval for the launchd worker. Default: 60.

  --skip-ssh-import
      Skip importing ~/.ssh even if --source-home is provided.

  --skip-state-import
      Skip importing ~/Library/Application Support/autosimlab even if --source-home is provided.

  --run-doctor
      Run autosimlab-net doctor at the end. Deployment continues even if doctor reports issues.

  --yes
      Non-interactive mode. Accept defaults and skip prompts.

  -h, --help
      Show this help text.

Examples:
  ./bootstrap_mac.command

  ./bootstrap_mac.command \
    --bundle ~/Desktop/autosimlab-migration-my-mac-20260317-103000.tar.gz \
    --install-worker \
    --run-doctor

  ./bootstrap_mac.command \
    --source-repo chenn@old-mac.local:/Users/chenn/Document2/autosimlab \
    --source-home chenn@old-mac.local:/Users/chenn \
    --install-worker \
    --run-doctor \
    --yes
EOF
}

is_interactive() {
  [[ -t 0 && -t 1 ]]
}

prompt_yes_no() {
  local message="$1"
  local default_answer="$2"
  local reply=""

  while true; do
    if [[ "$default_answer" == "y" ]]; then
      read -r -p "$message [Y/n] " reply
      reply="${reply:-y}"
    else
      read -r -p "$message [y/N] " reply
      reply="${reply:-n}"
    fi
    case "$reply" in
      y|Y|yes|YES|Yes) return 0 ;;
      n|N|no|NO|No) return 1 ;;
    esac
  done
}

prompt_value() {
  local message="$1"
  local value=""
  read -r -p "$message" value
  printf '%s' "$value"
}

ensure_macos() {
  [[ "$(uname -s)" == "Darwin" ]] || die "This bootstrap script is intended for macOS."
}

cleanup() {
  if [[ -n "$BUNDLE_TEMP_DIR" && -d "$BUNDLE_TEMP_DIR" ]]; then
    rm -rf "$BUNDLE_TEMP_DIR"
  fi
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

  if command_exists brew; then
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
  fi

  die "Python 3.12+ is required. Install it first or rerun with --python <path>."
}

is_remote_source() {
  [[ "$1" == *:* ]]
}

join_source_path() {
  local base="$1"
  local suffix="$2"
  local trimmed_base="${base%/}"
  local trimmed_suffix="${suffix#/}"

  if is_remote_source "$trimmed_base"; then
    trimmed_suffix="$(printf '%s' "$trimmed_suffix" | sed 's/ /\\ /g')"
  fi

  printf '%s/%s' "$trimmed_base" "$trimmed_suffix"
}

resolve_bundle_sources() {
  [[ -n "$BUNDLE_PATH" ]] || return 0

  if [[ -d "$BUNDLE_PATH" ]]; then
    BUNDLE_ROOT="$(cd "$BUNDLE_PATH" && pwd)"
  elif [[ -f "$BUNDLE_PATH" ]]; then
    command_exists tar || die "tar is required to import bundle archives."
    BUNDLE_TEMP_DIR="$(mktemp -d "${TMPDIR:-/tmp}/autosimlab-bundle.XXXXXX")"
    tar -xzf "$BUNDLE_PATH" -C "$BUNDLE_TEMP_DIR"
    BUNDLE_ROOT="$BUNDLE_TEMP_DIR"
  else
    die "Bundle path not found: $BUNDLE_PATH"
  fi

  if [[ ! -d "$BUNDLE_ROOT/repo" && ! -d "$BUNDLE_ROOT/home" ]]; then
    die "Bundle is missing expected repo/ or home/ content: $BUNDLE_PATH"
  fi

  if [[ -z "$SOURCE_REPO" && -d "$BUNDLE_ROOT/repo" ]]; then
    SOURCE_REPO="$BUNDLE_ROOT/repo"
  fi
  if [[ -z "$SOURCE_HOME" && -d "$BUNDLE_ROOT/home" ]]; then
    SOURCE_HOME="$BUNDLE_ROOT/home"
  fi
}

ensure_backup_root() {
  if [[ -z "$BACKUP_ROOT" ]]; then
    BACKUP_ROOT="$ROOT/runtime/bootstrap-backups/$(date +%Y%m%d-%H%M%S)"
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

copy_repo_config() {
  local filename=""
  mkdir -p "$LOCAL_CONFIG_DIR"
  backup_dir_if_exists "$LOCAL_CONFIG_DIR" "app-support/config/net"
  for filename in profiles.yaml targets.yaml monitoring.yaml; do
    if ! is_remote_source "$SOURCE_REPO" && [[ ! -f "$SOURCE_REPO/config/net/$filename" ]]; then
      die "Missing config file in source repo: $SOURCE_REPO/config/net/$filename"
    fi
    rsync -a "$(join_source_path "$SOURCE_REPO" "config/net/$filename")" "$LOCAL_CONFIG_DIR/$filename"
  done
  say "Imported machine-local config/net into $LOCAL_CONFIG_DIR from $SOURCE_REPO"
}

fix_ssh_permissions() {
  if [[ -d "$HOME/.ssh" ]]; then
    chmod 700 "$HOME/.ssh"
    find "$HOME/.ssh" -type d -exec chmod 700 {} \;
    find "$HOME/.ssh" -type f -exec chmod 600 {} \;
  fi
}

copy_ssh() {
  if ! is_remote_source "$SOURCE_HOME" && [[ ! -d "$SOURCE_HOME/.ssh" ]]; then
    warn "Skipping SSH import; source does not contain .ssh: $SOURCE_HOME"
    return 0
  fi
  mkdir -p "$HOME/.ssh"
  backup_dir_if_exists "$HOME/.ssh" "home/.ssh"
  rsync -a "$(join_source_path "$SOURCE_HOME" ".ssh/")" "$HOME/.ssh/"
  fix_ssh_permissions
  say "Imported ~/.ssh from $SOURCE_HOME"
}

copy_state() {
  local app_support_dir="$HOME/Library/Application Support/autosimlab"
  if ! is_remote_source "$SOURCE_HOME" && [[ ! -d "$SOURCE_HOME/Library/Application Support/autosimlab" ]]; then
    warn "Skipping autosimlab app state import; source does not contain app support data: $SOURCE_HOME"
    return 0
  fi
  mkdir -p "$app_support_dir"
  backup_dir_if_exists "$app_support_dir" "app-support/autosimlab"
  rsync -a "$(join_source_path "$SOURCE_HOME" "Library/Application Support/autosimlab/")" "$app_support_dir/"
  say "Imported autosimlab app state from $SOURCE_HOME"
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

install_dependencies() {
  say "Upgrading pip"
  "$VENV_PYTHON" -m pip install --upgrade pip
  say "Installing autosimlab in editable mode"
  "$VENV_PYTHON" -m pip install -e "$ROOT"
}

write_worker_plist() {
  local plist_path="$1"
  local log_dir="$HOME/Library/Logs/autosimlab"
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

install_worker() {
  local plist_path="$HOME/Library/LaunchAgents/$WORKER_LABEL.plist"
  local launchd_target="gui/$(id -u)"

  write_worker_plist "$plist_path"

  if launchctl print "$launchd_target/$WORKER_LABEL" >/dev/null 2>&1; then
    launchctl bootout "$launchd_target" "$plist_path" >/dev/null 2>&1 || true
  fi

  if launchctl bootstrap "$launchd_target" "$plist_path" >/dev/null 2>&1; then
    launchctl enable "$launchd_target/$WORKER_LABEL" >/dev/null 2>&1 || true
    launchctl kickstart -k "$launchd_target/$WORKER_LABEL" >/dev/null 2>&1 || true
  else
    warn "launchctl bootstrap failed; trying legacy load fallback"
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
      warn "autosimlab-net doctor reported issues. Review config/net, SSH aliases, and VPN app paths."
    fi
  fi
}

collect_interactive_inputs() {
  if ! is_interactive || [[ "$YES" -eq 1 ]]; then
    return 0
  fi

  if [[ -z "$BUNDLE_PATH" && -z "$SOURCE_REPO" && -z "$SOURCE_HOME" ]] && prompt_yes_no "Import from an autosimlab export bundle?" "n"; then
    BUNDLE_PATH="$(prompt_value "Bundle path (.tar.gz or extracted directory): ")"
    resolve_bundle_sources
  fi

  if [[ -z "$SOURCE_REPO" ]] && prompt_yes_no "Import config/net from another autosimlab checkout?" "n"; then
    SOURCE_REPO="$(prompt_value "Source repo path or rsync source: ")"
  fi

  if [[ -z "$SOURCE_HOME" ]] && prompt_yes_no "Import ~/.ssh and autosimlab state from another Mac/home?" "n"; then
    SOURCE_HOME="$(prompt_value "Source home path or rsync source: ")"
  fi

  if [[ -n "$SOURCE_HOME" ]]; then
    if ! prompt_yes_no "Import ~/.ssh from $SOURCE_HOME?" "y"; then
      COPY_SSH=0
    fi
    if ! prompt_yes_no "Import autosimlab app state from $SOURCE_HOME?" "y"; then
      COPY_STATE=0
    fi
  fi

  if [[ "$INSTALL_WORKER" -eq 0 ]] && prompt_yes_no "Install launchd background worker?" "n"; then
    INSTALL_WORKER=1
  fi

  if [[ "$RUN_DOCTOR" -eq 0 ]] && prompt_yes_no "Run autosimlab-net doctor after installation?" "y"; then
    RUN_DOCTOR=1
  fi
}

parse_args() {
  while [[ $# -gt 0 ]]; do
    case "$1" in
      --bundle)
        [[ $# -ge 2 ]] || die "--bundle requires a value"
        BUNDLE_PATH="$2"
        shift 2
        ;;
      --source-home)
        [[ $# -ge 2 ]] || die "--source-home requires a value"
        SOURCE_HOME="$2"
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
      --install-worker)
        INSTALL_WORKER=1
        shift
        ;;
      --worker-interval)
        [[ $# -ge 2 ]] || die "--worker-interval requires a value"
        WORKER_INTERVAL="$2"
        shift 2
        ;;
      --skip-ssh-import)
        COPY_SSH=0
        shift
        ;;
      --skip-state-import)
        COPY_STATE=0
        shift
        ;;
      --run-doctor)
        RUN_DOCTOR=1
        shift
        ;;
      --yes)
        YES=1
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
  command_exists rsync || die "rsync is required."
  command_exists ssh || warn "ssh was not found in PATH; SSH-based import and cluster access will not work."
  resolve_bundle_sources

  collect_interactive_inputs

  base_python="$(choose_python)"
  say "Using Python: $base_python"
  ensure_venv "$base_python"
  install_dependencies

  if [[ -n "$SOURCE_REPO" ]]; then
    copy_repo_config
  fi

  if [[ -n "$SOURCE_HOME" && "$COPY_SSH" -eq 1 ]]; then
    copy_ssh
  fi

  if [[ -n "$SOURCE_HOME" && "$COPY_STATE" -eq 1 ]]; then
    copy_state
  fi

  if [[ "$INSTALL_WORKER" -eq 1 ]]; then
    install_worker
  fi

  run_smoke_checks

  printf '\n'
  say "Bootstrap complete."
  printf '  Repo: %s\n' "$ROOT"
  printf '  Venv: %s\n' "$VENV_DIR"
  if [[ -d "$LOCAL_CONFIG_DIR" ]]; then
    printf '  Active config: %s\n' "$LOCAL_CONFIG_DIR"
  else
    printf '  Active config: %s (fallback to repo config/net if missing)\n' "$LOCAL_CONFIG_DIR"
  fi
  printf '  Bundle: %s\n' "${BUNDLE_PATH:-skipped}"
  printf '  Config import: %s\n' "${SOURCE_REPO:-skipped}"
  if [[ -n "$SOURCE_HOME" && "$COPY_SSH" -eq 1 ]]; then
    printf '  SSH import: %s\n' "$SOURCE_HOME"
  else
    printf '  SSH import: skipped\n'
  fi
  if [[ -n "$SOURCE_HOME" && "$COPY_STATE" -eq 1 ]]; then
    printf '  App state import: %s\n' "$SOURCE_HOME"
  else
    printf '  App state import: skipped\n'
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
  printf '  open "%s"\n' "$LOCAL_CONFIG_DIR"
  printf '  python scripts/autosimlab-net doctor\n'
  printf '  python scripts/autosimlab dashboard-session --open\n'
}

main "$@"
