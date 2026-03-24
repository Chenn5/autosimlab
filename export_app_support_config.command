#!/bin/bash
set -euo pipefail

APP_SUPPORT_ROOT="$HOME/Library/Application Support/autosimlab"
LOCAL_CONFIG_DIR="$APP_SUPPORT_ROOT/config/net"
LOCAL_RUNS_DIR="$APP_SUPPORT_ROOT/runs"
IMPORTED_RUNS_DIR="$APP_SUPPORT_ROOT/imported_runs"
OUTPUT_PATH=""
STAGE_DIR=""

say() {
  printf '[autosimlab-export] %s\n' "$*"
}

die() {
  printf '[autosimlab-export] Error: %s\n' "$*" >&2
  exit 1
}

usage() {
  cat <<'EOF'
Usage: ./export_app_support_config.command [options]

Options:
  --output <path>
      Output archive path. Default:
      ~/Desktop/autosimlab-config-<hostname>-<timestamp>.tar.gz

  -h, --help
      Show this help text.

Examples:
  ./export_app_support_config.command

  ./export_app_support_config.command --output ~/Desktop/autosimlab-config.tar.gz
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
  printf '%s/Desktop/autosimlab-config-%s-%s.tar.gz' "$HOME" "$host_name" "$(date +%Y%m%d-%H%M%S)"
}

stage_config() {
  local filename=""

  [[ -d "$LOCAL_CONFIG_DIR" ]] || die "Machine-local config directory does not exist: $LOCAL_CONFIG_DIR"

  mkdir -p "$STAGE_DIR/autosimlab-config/config/net"
  for filename in profiles.yaml targets.yaml monitoring.yaml; do
    [[ -f "$LOCAL_CONFIG_DIR/$filename" ]] || die "Missing $LOCAL_CONFIG_DIR/$filename"
    rsync -a "$LOCAL_CONFIG_DIR/$filename" "$STAGE_DIR/autosimlab-config/config/net/$filename"
  done

  cat >"$STAGE_DIR/autosimlab-config/manifest.txt" <<EOF
AutoSimLab config export
created_at=$(date '+%Y-%m-%d %H:%M:%S %z')
source_host=$(scutil --get ComputerName 2>/dev/null || hostname)
source_user=$USER
source_app_support_root=$APP_SUPPORT_ROOT
source_config_dir=$LOCAL_CONFIG_DIR
source_runs_dir=$LOCAL_RUNS_DIR
source_imported_runs_dir=$IMPORTED_RUNS_DIR
export_scope=config_only
EOF
}

create_archive() {
  mkdir -p "$(dirname "$OUTPUT_PATH")"
  rm -f "$OUTPUT_PATH"
  tar -C "$STAGE_DIR" -czf "$OUTPUT_PATH" autosimlab-config
}

parse_args() {
  while [[ $# -gt 0 ]]; do
    case "$1" in
      --output)
        [[ $# -ge 2 ]] || die "--output requires a value"
        OUTPUT_PATH="$2"
        shift 2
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

  if [[ -z "$OUTPUT_PATH" ]]; then
    OUTPUT_PATH="$(default_output_path)"
  fi

  STAGE_DIR="$(mktemp -d "${TMPDIR:-/tmp}/autosimlab-export-config.XXXXXX")"
  stage_config
  create_archive

  printf '\n'
  say "Config archive created."
  printf '  Archive: %s\n' "$OUTPUT_PATH"
  printf '  Source: %s\n' "$LOCAL_CONFIG_DIR"
  printf '  Note: this archive contains only config/net, not runs.sqlite3 or run workspaces.\n'
  printf '        Stable local runs live under %s\n' "$LOCAL_RUNS_DIR"
  printf '        Imported remote runs live under %s\n' "$IMPORTED_RUNS_DIR"
  printf '\nImport on another Mac with:\n'
  printf '  ./deploy_mac.command --config-archive "%s" --install-worker --run-doctor\n' "$OUTPUT_PATH"
}

main "$@"
