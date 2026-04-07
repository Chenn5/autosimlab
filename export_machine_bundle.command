#!/bin/bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")" && pwd)"

APP_DATA_ROOT="$HOME/Library/Application Support/autosimlab"
CONFIG_DIR="$APP_DATA_ROOT/config/net"
EASYCONNECT_DIR="$HOME/easyconnect-docker"
HILLSTONE_DIR="$HOME/hillstone-docker"
EASYCONNECT_STATE_FILE="$HOME/.easyconn"
SSH_DIR="$HOME/.ssh"

OUTPUT_PATH=""
STAGE_DIR=""
ARCHIVE_PATH=""

say() {
  printf '[autosimlab-machine-export] %s\n' "$*"
}

die() {
  printf '[autosimlab-machine-export] Error: %s\n' "$*" >&2
  exit 1
}

usage() {
  cat <<'EOF'
Usage: ./export_machine_bundle.command [options]

Options:
  --output <path>
      Output encrypted bundle path. Default:
      ~/Desktop/autosimlab-machine-<hostname>-<timestamp>.tar.gz.enc

  -h, --help
      Show this help text.

Notes:
  - The bundle includes machine-local config, VPN compose directories, .easyconn,
    and ~/.ssh including private keys.
  - The output is encrypted with openssl. You will be prompted for a passphrase.
  - Runtime data such as runs.sqlite3, runs/, and imported_runs/ is not included.
  - Container-generated files such as runtime/container-ssh/config,
    runtime/container-config/net, and runtime/container-router/sing-box.json are
    not included; they will be regenerated on the destination machine.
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
  [[ "$(uname -s)" == "Darwin" ]] || die "This export script is intended for macOS."
}

command_exists() {
  command -v "$1" >/dev/null 2>&1
}

default_output_path() {
  local host_name=""
  host_name="$(scutil --get LocalHostName 2>/dev/null || hostname -s 2>/dev/null || echo mac)"
  host_name="$(printf '%s' "$host_name" | tr '[:space:]/:' '---')"
  printf '%s/Desktop/autosimlab-machine-%s-%s.tar.gz.enc' "$HOME" "$host_name" "$(date +%Y%m%d-%H%M%S)"
}

stage_dir_if_exists() {
  local source_dir="$1"
  local dest_dir="$2"
  shift 2

  if [[ ! -d "$source_dir" ]]; then
    return 1
  fi

  mkdir -p "$dest_dir"
  rsync -a "$@" "$source_dir/" "$dest_dir/"
  return 0
}

stage_file_if_exists() {
  local source_file="$1"
  local dest_file="$2"

  if [[ ! -f "$source_file" ]]; then
    return 1
  fi

  mkdir -p "$(dirname "$dest_file")"
  cp -p "$source_file" "$dest_file"
  return 0
}

canonicalize_staged_machine_local_paths() {
  local python_bin="$ROOT/.venv/bin/python"
  if [[ ! -x "$python_bin" ]]; then
    python_bin="$(command -v python3 || true)"
  fi
  [[ -n "$python_bin" ]] || die "python3 is required to canonicalize staged machine-local paths."

  if ! AUTOSIMLAB_EXPORT_STAGE_ROOT="$1" \
    PYTHONPATH="$ROOT/src${PYTHONPATH:+:$PYTHONPATH}" "$python_bin" - <<'PY'
import os
from pathlib import Path

from autosimlab.config import rewrite_machine_local_config_file
from autosimlab.system import rewrite_machine_local_text_file

stage_root = Path(os.environ["AUTOSIMLAB_EXPORT_STAGE_ROOT"])
updated: list[Path] = []

profiles_path = stage_root / "app_support" / "config" / "net" / "profiles.yaml"
if profiles_path.exists() and rewrite_machine_local_config_file(profiles_path, prefer_tilde=True):
    updated.append(profiles_path)

for project_name in ("easyconnect-docker", "hillstone-docker"):
    project_dir = stage_root / "vpn" / project_name
    for relative_name in (".env", "compose.yaml", "compose.yml"):
        candidate = project_dir / relative_name
        if candidate.exists() and rewrite_machine_local_text_file(candidate, prefer_tilde=True):
            updated.append(candidate)

for path in updated:
    print(f"[autosimlab-machine-export] Canonicalized {path}")
PY
  then
    die "Unable to canonicalize staged machine-local paths."
  fi
}

write_manifest() {
  local bundle_root="$1"
  local config_present="$2"
  local easyconnect_present="$3"
  local hillstone_present="$4"
  local easyconn_present="$5"
  local ssh_present="$6"
  local repo_branch=""
  local repo_commit=""

  if command_exists git && git -C "$ROOT" rev-parse --is-inside-work-tree >/dev/null 2>&1; then
    repo_branch="$(git -C "$ROOT" rev-parse --abbrev-ref HEAD 2>/dev/null || true)"
    repo_commit="$(git -C "$ROOT" rev-parse HEAD 2>/dev/null || true)"
  fi

  cat >"$bundle_root/manifest.yaml" <<EOF
bundle_version: 1
created_at: "$(date '+%Y-%m-%d %H:%M:%S %z')"
source_host: "$(scutil --get ComputerName 2>/dev/null || hostname)"
source_user: "$USER"
contents:
  config_net: $config_present
  easyconnect_compose: $easyconnect_present
  hillstone_compose: $hillstone_present
  easyconnect_state: $easyconn_present
  ssh: $ssh_present
  includes_private_keys: $ssh_present
repo:
  root: "$ROOT"
  branch: "$repo_branch"
  commit: "$repo_commit"
paths:
  app_data_root: "$APP_DATA_ROOT"
  easyconnect_dir: "$EASYCONNECT_DIR"
  hillstone_dir: "$HILLSTONE_DIR"
  easyconnect_state_file: "$EASYCONNECT_STATE_FILE"
  ssh_dir: "$SSH_DIR"
notes:
  - "Encrypted with openssl enc -aes-256-cbc -pbkdf2"
  - "Runtime data such as runs.sqlite3, runs/, and imported_runs/ is not included"
  - "Container-generated files under runtime/ are not included and will be regenerated"
EOF
}

write_meta_files() {
  local bundle_root="$1"

  mkdir -p "$bundle_root/meta"
  cat >"$bundle_root/meta/export.txt" <<EOF
AutoSimLab machine bundle export
created_at=$(date '+%Y-%m-%d %H:%M:%S %z')
source_host=$(scutil --get ComputerName 2>/dev/null || hostname)
source_user=$USER
app_data_root=$APP_DATA_ROOT
easyconnect_dir=$EASYCONNECT_DIR
hillstone_dir=$HILLSTONE_DIR
easyconnect_state_file=$EASYCONNECT_STATE_FILE
ssh_dir=$SSH_DIR
export_scope=machine_bundle
runtime_data_included=false
EOF

  if command_exists git && git -C "$ROOT" rev-parse --is-inside-work-tree >/dev/null 2>&1; then
    {
      printf 'branch=%s\n' "$(git -C "$ROOT" rev-parse --abbrev-ref HEAD 2>/dev/null || true)"
      printf 'commit=%s\n' "$(git -C "$ROOT" rev-parse HEAD 2>/dev/null || true)"
      printf 'status_begin\n'
      git -C "$ROOT" status --short || true
      printf 'status_end\n'
    } >"$bundle_root/meta/git.txt"
  fi
}

create_encrypted_archive() {
  local bundle_root_name="$1"

  mkdir -p "$(dirname "$OUTPUT_PATH")"
  ARCHIVE_PATH="$STAGE_DIR/$bundle_root_name.tar.gz"
  tar -C "$STAGE_DIR" -czf "$ARCHIVE_PATH" "$bundle_root_name"
  rm -f "$OUTPUT_PATH"
  say "Encrypting machine bundle with openssl; you will be prompted for a passphrase."
  openssl enc -aes-256-cbc -pbkdf2 -salt -in "$ARCHIVE_PATH" -out "$OUTPUT_PATH"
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
  local bundle_root=""
  local config_present=false
  local easyconnect_present=false
  local hillstone_present=false
  local easyconn_present=false
  local ssh_present=false

  trap cleanup EXIT
  parse_args "$@"
  ensure_macos
  command_exists rsync || die "rsync is required."
  command_exists tar || die "tar is required."
  command_exists openssl || die "openssl is required."

  if [[ -z "$OUTPUT_PATH" ]]; then
    OUTPUT_PATH="$(default_output_path)"
  fi

  STAGE_DIR="$(mktemp -d "${TMPDIR:-/tmp}/autosimlab-machine-bundle.XXXXXX")"
  bundle_root="$STAGE_DIR/autosimlab-machine-bundle"
  mkdir -p "$bundle_root"

  if stage_dir_if_exists "$CONFIG_DIR" "$bundle_root/app_support/config/net" --exclude 'backups/'; then
    config_present=true
  else
    die "Machine-local config directory does not exist: $CONFIG_DIR"
  fi

  if stage_dir_if_exists "$EASYCONNECT_DIR" "$bundle_root/vpn/easyconnect-docker" --exclude 'backups/'; then
    easyconnect_present=true
  fi
  if stage_dir_if_exists "$HILLSTONE_DIR" "$bundle_root/vpn/hillstone-docker" --exclude 'backups/'; then
    hillstone_present=true
  fi
  if stage_file_if_exists "$EASYCONNECT_STATE_FILE" "$bundle_root/vpn/easyconnect-state/.easyconn"; then
    easyconn_present=true
  fi
  if stage_dir_if_exists "$SSH_DIR" "$bundle_root/ssh" --exclude 'control*' --exclude '*.sock' --exclude '.DS_Store'; then
    ssh_present=true
  fi

  canonicalize_staged_machine_local_paths "$bundle_root"

  write_manifest "$bundle_root" "$config_present" "$easyconnect_present" "$hillstone_present" "$easyconn_present" "$ssh_present"
  write_meta_files "$bundle_root"
  create_encrypted_archive "autosimlab-machine-bundle"

  printf '\n'
  say "Encrypted machine bundle created."
  printf '  Bundle: %s\n' "$OUTPUT_PATH"
  printf '  Config: %s\n' "$CONFIG_DIR"
  printf '  EasyConnect compose: %s\n' "$([ "$easyconnect_present" = true ] && printf 'included' || printf 'missing')"
  printf '  Hillstone compose: %s\n' "$([ "$hillstone_present" = true ] && printf 'included' || printf 'missing')"
  printf '  .easyconn: %s\n' "$([ "$easyconn_present" = true ] && printf 'included' || printf 'missing')"
  printf '  ~/.ssh: %s\n' "$([ "$ssh_present" = true ] && printf 'included' || printf 'missing')"
  printf '  Runtime data: excluded\n'
  printf '\nRestore on another Mac with:\n'
  printf '  ./restore_machine_bundle.command --bundle "%s"\n' "$OUTPUT_PATH"
}

main "$@"
