#!/bin/bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")" && pwd)"
cd "$ROOT"

OUTPUT_PATH=""
INCLUDE_SSH=1
INCLUDE_STATE=1
STAGE_DIR=""
LOCAL_CONFIG_DIR="$HOME/Library/Application Support/autosimlab/config/net"

say() {
  printf '[autosimlab-export] %s\n' "$*"
}

warn() {
  printf '[autosimlab-export] Warning: %s\n' "$*" >&2
}

die() {
  printf '[autosimlab-export] Error: %s\n' "$*" >&2
  exit 1
}

usage() {
  cat <<'EOF'
Usage: ./export_mac_bundle.command [options]

Options:
  --output <path>
      Output bundle path. Default:
      ~/Desktop/autosimlab-migration-<hostname>-<timestamp>.tar.gz

  --skip-ssh
      Do not include ~/.ssh in the bundle.

  --skip-state
      Do not include ~/Library/Application Support/autosimlab in the bundle.

  -h, --help
      Show this help text.

Examples:
  ./export_mac_bundle.command

  ./export_mac_bundle.command --output ~/Desktop/autosimlab-transfer.tar.gz

  ./export_mac_bundle.command --skip-ssh
EOF
}

cleanup() {
  if [[ -n "$STAGE_DIR" && -d "$STAGE_DIR" ]]; then
    rm -rf "$STAGE_DIR"
  fi
}

ensure_macos() {
  [[ "$(uname -s)" == "Darwin" ]] || die "This export script is intended for macOS."
}

command_exists() {
  command -v "$1" >/dev/null 2>&1
}

default_output_path() {
  local host_name=""
  host_name="$(scutil --get LocalHostName 2>/dev/null || hostname -s 2>/dev/null || echo mac)"
  host_name="$(printf '%s' "$host_name" | tr '[:space:]/:' '---')"
  printf '%s/Desktop/autosimlab-migration-%s-%s.tar.gz' "$HOME" "$host_name" "$(date +%Y%m%d-%H%M%S)"
}

ensure_repo_layout() {
  local file=""
  for file in config/net/profiles.yaml config/net/targets.yaml config/net/monitoring.yaml; do
    [[ -f "$ROOT/$file" ]] || die "Expected file not found: $ROOT/$file"
  done
}

stage_repo_config() {
  local filename=""
  local source_path=""
  mkdir -p "$STAGE_DIR/repo/config/net"
  for filename in profiles.yaml targets.yaml monitoring.yaml; do
    if [[ -f "$LOCAL_CONFIG_DIR/$filename" ]]; then
      source_path="$LOCAL_CONFIG_DIR/$filename"
    else
      source_path="$ROOT/config/net/$filename"
    fi
    rsync -a "$source_path" "$STAGE_DIR/repo/config/net/$filename"
  done
  say "Staged active config/net"
}

stage_ssh() {
  if [[ ! -d "$HOME/.ssh" ]]; then
    warn "Skipping ~/.ssh because it does not exist."
    return 0
  fi
  mkdir -p "$STAGE_DIR/home/.ssh"
  rsync -a "$HOME/.ssh/" "$STAGE_DIR/home/.ssh/"
  say "Staged ~/.ssh"
}

stage_state() {
  local state_root="$HOME/Library/Application Support/autosimlab"
  if [[ ! -d "$state_root" ]]; then
    warn "Skipping autosimlab app state because it does not exist."
    return 0
  fi
  mkdir -p "$STAGE_DIR/home/Library/Application Support/autosimlab"
  rsync -a "$state_root/" "$STAGE_DIR/home/Library/Application Support/autosimlab/"
  say "Staged autosimlab app state"
}

write_manifest() {
  cat >"$STAGE_DIR/manifest.txt" <<EOF
AutoSimLab migration bundle
created_at=$(date '+%Y-%m-%d %H:%M:%S %z')
source_host=$(scutil --get ComputerName 2>/dev/null || hostname)
source_user=$USER
repo_root=$ROOT
includes_config=yes
includes_ssh=$([[ "$INCLUDE_SSH" -eq 1 ]] && echo yes || echo no)
includes_state=$([[ "$INCLUDE_STATE" -eq 1 ]] && echo yes || echo no)
EOF
}

create_archive() {
  mkdir -p "$(dirname "$OUTPUT_PATH")"
  rm -f "$OUTPUT_PATH"
  tar -C "$STAGE_DIR" -czf "$OUTPUT_PATH" .
}

parse_args() {
  while [[ $# -gt 0 ]]; do
    case "$1" in
      --output)
        [[ $# -ge 2 ]] || die "--output requires a value"
        OUTPUT_PATH="$2"
        shift 2
        ;;
      --skip-ssh)
        INCLUDE_SSH=0
        shift
        ;;
      --skip-state)
        INCLUDE_STATE=0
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
  trap cleanup EXIT
  parse_args "$@"
  ensure_macos
  command_exists rsync || die "rsync is required."
  command_exists tar || die "tar is required."
  ensure_repo_layout

  if [[ -z "$OUTPUT_PATH" ]]; then
    OUTPUT_PATH="$(default_output_path)"
  fi

  STAGE_DIR="$(mktemp -d "${TMPDIR:-/tmp}/autosimlab-export.XXXXXX")"
  stage_repo_config
  if [[ "$INCLUDE_SSH" -eq 1 ]]; then
    stage_ssh
  fi
  if [[ "$INCLUDE_STATE" -eq 1 ]]; then
    stage_state
  fi
  write_manifest
  create_archive

  printf '\n'
  say "Export bundle created."
  printf '  Bundle: %s\n' "$OUTPUT_PATH"
  printf '  Includes config: yes\n'
  printf '  Includes ~/.ssh: %s\n' "$([[ "$INCLUDE_SSH" -eq 1 ]] && echo yes || echo no)"
  printf '  Includes app state: %s\n' "$([[ "$INCLUDE_STATE" -eq 1 ]] && echo yes || echo no)"
  printf '\nImport on the new Mac with:\n'
  printf '  ./bootstrap_mac.command --bundle "%s" --install-worker --run-doctor\n' "$OUTPUT_PATH"
  printf '\nSecurity note: this bundle may contain SSH private keys and app state. Keep it on trusted storage only.\n'
}

main "$@"
