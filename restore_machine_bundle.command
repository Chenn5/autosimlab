#!/bin/bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")" && pwd)"
cd "$ROOT"

APP_DATA_ROOT="$HOME/Library/Application Support/autosimlab"
CONFIG_DIR="$APP_DATA_ROOT/config/net"
EASYCONNECT_DIR="$HOME/easyconnect-docker"
HILLSTONE_DIR="$HOME/hillstone-docker"
EASYCONNECT_STATE_FILE="$HOME/.easyconn"
SSH_DIR="$HOME/.ssh"

BUNDLE_PATH=""
SKIP_DOCTOR=0
SKIP_REBUILD=0
STAGE_DIR=""
ARCHIVE_PATH=""
BACKUP_ROOT=""

say() {
  printf '[autosimlab-machine-restore] %s\n' "$*"
}

warn() {
  printf '[autosimlab-machine-restore] Warning: %s\n' "$*" >&2
}

die() {
  printf '[autosimlab-machine-restore] Error: %s\n' "$*" >&2
  exit 1
}

usage() {
  cat <<'EOF'
Usage: ./restore_machine_bundle.command --bundle <path> [options]

Options:
  --bundle <path>
      Encrypted machine bundle created by export_machine_bundle.command.

  --skip-doctor
      Restore files and refresh the local environment, but skip autosimlab-net doctor.

  --skip-rebuild
      Restore files and refresh the local environment, but skip AutoSimLab Container rebuild.

  -h, --help
      Show this help text.
EOF
}

cleanup() {
  if [[ -n "$STAGE_DIR" && -d "$STAGE_DIR" ]]; then
    rm -rf "$STAGE_DIR"
  fi
  if [[ -n "$ARCHIVE_PATH" && -f "$ARCHIVE_PATH" ]]; then
    rm -f "$ARCHIVE_PATH"
  fi
}

ensure_macos() {
  [[ "$(uname -s)" == "Darwin" ]] || die "This restore script is intended for macOS."
}

command_exists() {
  command -v "$1" >/dev/null 2>&1
}

ensure_backup_root() {
  if [[ -z "$BACKUP_ROOT" ]]; then
    BACKUP_ROOT="$ROOT/runtime/machine-bundle-backups/$(date +%Y%m%d-%H%M%S)"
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

backup_file_if_exists() {
  local source_file="$1"
  local relative_dest="$2"

  if [[ -f "$source_file" ]]; then
    ensure_backup_root
    mkdir -p "$(dirname "$BACKUP_ROOT/$relative_dest")"
    cp -p "$source_file" "$BACKUP_ROOT/$relative_dest"
    say "Backed up $source_file -> $BACKUP_ROOT/$relative_dest"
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
      --skip-doctor)
        SKIP_DOCTOR=1
        shift
        ;;
      --skip-rebuild)
        SKIP_REBUILD=1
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

decrypt_bundle() {
  [[ -n "$BUNDLE_PATH" ]] || die "--bundle is required"
  [[ -f "$BUNDLE_PATH" ]] || die "Bundle not found: $BUNDLE_PATH"

  STAGE_DIR="$(mktemp -d "${TMPDIR:-/tmp}/autosimlab-machine-restore.XXXXXX")"
  ARCHIVE_PATH="$STAGE_DIR/autosimlab-machine-bundle.tar.gz"
  say "Decrypting machine bundle with openssl; you will be prompted for the passphrase."
  openssl enc -d -aes-256-cbc -pbkdf2 -in "$BUNDLE_PATH" -out "$ARCHIVE_PATH"
  tar -xzf "$ARCHIVE_PATH" -C "$STAGE_DIR"
}

bundle_root() {
  printf '%s' "$STAGE_DIR/autosimlab-machine-bundle"
}

restore_dir_if_present() {
  local source_dir="$1"
  local dest_dir="$2"

  if [[ ! -d "$source_dir" ]]; then
    return 1
  fi

  mkdir -p "$dest_dir"
  rsync -a "$source_dir/" "$dest_dir/"
  return 0
}

restore_file_if_present() {
  local source_file="$1"
  local dest_file="$2"

  if [[ ! -f "$source_file" ]]; then
    return 1
  fi

  mkdir -p "$(dirname "$dest_file")"
  cp -p "$source_file" "$dest_file"
  return 0
}

restore_bundle_contents() {
  local root=""
  root="$(bundle_root)"
  [[ -d "$root" ]] || die "Bundle payload is missing autosimlab-machine-bundle/"
  [[ -f "$root/manifest.yaml" ]] || die "Bundle manifest is missing."

  backup_dir_if_exists "$CONFIG_DIR" "app_support/config/net"
  backup_dir_if_exists "$EASYCONNECT_DIR" "vpn/easyconnect-docker"
  backup_dir_if_exists "$HILLSTONE_DIR" "vpn/hillstone-docker"
  backup_file_if_exists "$EASYCONNECT_STATE_FILE" "vpn/easyconnect-state/.easyconn"
  backup_dir_if_exists "$SSH_DIR" "ssh"

  restore_dir_if_present "$root/app_support/config/net" "$CONFIG_DIR" || die "Bundle missing app_support/config/net"
  restore_dir_if_present "$root/vpn/easyconnect-docker" "$EASYCONNECT_DIR" || warn "Bundle did not include easyconnect-docker"
  restore_dir_if_present "$root/vpn/hillstone-docker" "$HILLSTONE_DIR" || warn "Bundle did not include hillstone-docker"
  restore_file_if_present "$root/vpn/easyconnect-state/.easyconn" "$EASYCONNECT_STATE_FILE" || warn "Bundle did not include .easyconn"
  restore_dir_if_present "$root/ssh" "$SSH_DIR" || warn "Bundle did not include ~/.ssh"

  if [[ -d "$SSH_DIR" ]]; then
    chmod 700 "$SSH_DIR" || true
  fi
  if [[ -f "$EASYCONNECT_STATE_FILE" ]]; then
    chmod 600 "$EASYCONNECT_STATE_FILE" || true
  fi
}

refresh_local_environment() {
  local -a deploy_args=()
  if [[ "$SKIP_DOCTOR" -eq 0 ]]; then
    deploy_args+=("--run-doctor")
  fi

  say "Refreshing local Python environment"
  "$ROOT/deploy_mac.command" "${deploy_args[@]}"
}

rebuild_container_stack() {
  if [[ "$SKIP_REBUILD" -eq 1 ]]; then
    say "Skipping AutoSimLab container rebuild"
    return 0
  fi

  say "Rebuilding AutoSimLab container stack"
  AUTOSIMLAB_CONTAINER_NO_OPEN=1 "$ROOT/AutoSimLab Container Rebuild.command"
}

main() {
  trap cleanup EXIT
  parse_args "$@"
  ensure_macos
  command_exists rsync || die "rsync is required."
  command_exists tar || die "tar is required."
  command_exists openssl || die "openssl is required."

  decrypt_bundle
  restore_bundle_contents
  refresh_local_environment
  rebuild_container_stack

  printf '\n'
  say "Machine bundle restore complete."
  printf '  Bundle: %s\n' "$BUNDLE_PATH"
  printf '  App data root: %s\n' "$APP_DATA_ROOT"
  printf '  EasyConnect dir: %s\n' "$EASYCONNECT_DIR"
  printf '  Hillstone dir: %s\n' "$HILLSTONE_DIR"
  printf '  SSH dir: %s\n' "$SSH_DIR"
  if [[ -n "$BACKUP_ROOT" ]]; then
    printf '  Backups: %s\n' "$BACKUP_ROOT"
  fi
  if [[ "$SKIP_DOCTOR" -eq 1 ]]; then
    printf '  Doctor: skipped\n'
  else
    printf '  Doctor: completed via deploy_mac.command --run-doctor\n'
  fi
  if [[ "$SKIP_REBUILD" -eq 1 ]]; then
    printf '  Container rebuild: skipped\n'
  else
    printf '  Container rebuild: completed\n'
  fi
}

main "$@"
