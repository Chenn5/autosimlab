#!/bin/bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")" && pwd)"
cd "$ROOT"

PYTHON_BIN="$("$ROOT/scripts/container_python.sh")"
PORT="${AUTOSIMLAB_CONTAINER_DASHBOARD_PORT:-8878}"

"$PYTHON_BIN" "$ROOT/scripts/autosimlab-container" down --dashboard-port "$PORT" "$@"
printf 'AutoSimLab container stack stopped.\n'
