#!/bin/bash
set -euo pipefail

IMAGE_REF="autosimlab-core:local"
OUTPUT_PATH=""
METADATA_PATH=""
TMP_OUTPUT=""

say() {
  printf '[autosimlab-core-export] %s\n' "$*"
}

die() {
  printf '[autosimlab-core-export] Error: %s\n' "$*" >&2
  exit 1
}

usage() {
  cat <<'EOF'
Usage: ./export_autosimlab_core_image.command [options]

Options:
  --output <path>
      Output image archive path. Default:
      ~/Desktop/autosimlab-core-local-<timestamp>.tar.gz

  -h, --help
      Show this help text.

Notes:
  - This exports the already-built autosimlab-core:local image.
  - If the image is missing, run ./AutoSimLab Container Rebuild.command first.
  - Import on another machine via:
      ./restore_machine_bundle.command --bundle <bundle.tar.gz.enc> --image-archive <archive.tar.gz>
EOF
}

cleanup() {
  if [[ -n "$TMP_OUTPUT" && -f "$TMP_OUTPUT" ]]; then
    rm -f "$TMP_OUTPUT"
  fi
}

command_exists() {
  command -v "$1" >/dev/null 2>&1
}

default_output_path() {
  printf '%s/Desktop/autosimlab-core-local-%s.tar.gz' "$HOME" "$(date +%Y%m%d-%H%M%S)"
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
  command_exists docker || die "docker is required."
  command_exists gzip || die "gzip is required."

  if [[ -z "$OUTPUT_PATH" ]]; then
    OUTPUT_PATH="$(default_output_path)"
  fi
  METADATA_PATH="${OUTPUT_PATH%.tar.gz}.metadata.txt"
  TMP_OUTPUT="${OUTPUT_PATH}.tmp"

  docker image inspect "$IMAGE_REF" >/dev/null 2>&1 || die "Image $IMAGE_REF not found. Run ./AutoSimLab Container Rebuild.command first."

  mkdir -p "$(dirname "$OUTPUT_PATH")"
  rm -f "$OUTPUT_PATH" "$TMP_OUTPUT"

  say "Exporting $IMAGE_REF"
  docker save "$IMAGE_REF" | gzip -c >"$TMP_OUTPUT"
  mv "$TMP_OUTPUT" "$OUTPUT_PATH"

  {
    printf 'image=%s\n' "$IMAGE_REF"
    printf 'created_at=%s\n' "$(date '+%Y-%m-%d %H:%M:%S %z')"
    printf 'docker_image_id=%s\n' "$(docker image inspect "$IMAGE_REF" --format '{{.Id}}')"
    printf 'docker_repo_tags=%s\n' "$(docker image inspect "$IMAGE_REF" --format '{{join .RepoTags ","}}')"
  } >"$METADATA_PATH"

  printf '\n'
  say "Image archive created."
  printf '  Archive: %s\n' "$OUTPUT_PATH"
  printf '  Metadata: %s\n' "$METADATA_PATH"
  printf '\nLoad on another machine with:\n'
  printf '  ./restore_machine_bundle.command --bundle <bundle.tar.gz.enc> --image-archive "%s"\n' "$OUTPUT_PATH"
}

main "$@"
