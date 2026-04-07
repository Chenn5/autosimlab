#!/bin/bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")" && pwd)"
cd "$ROOT"

PYTHON_BIN="$("$ROOT/scripts/container_python.sh")"
PORT="${AUTOSIMLAB_CONTAINER_DASHBOARD_PORT:-8878}"

"$PYTHON_BIN" "$ROOT/scripts/autosimlab-container" build --dashboard-port "$PORT" "$@"

printf 'AutoSimLab container image rebuild complete.\n'
printf 'Use ./AutoSimLab Container.command to start locally.\n'
printf 'Use ./AutoSimLab Container Remote Access.command to start without opening a browser.\n'
