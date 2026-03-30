#!/bin/bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")" && pwd)"
cd "$ROOT"

PYTHON_BIN="$("$ROOT/scripts/container_python.sh")"
PORT="${AUTOSIMLAB_CONTAINER_DASHBOARD_PORT:-8878}"
SHOULD_OPEN="${AUTOSIMLAB_CONTAINER_NO_OPEN:-0}"

"$PYTHON_BIN" "$ROOT/scripts/autosimlab-container" up --build --dashboard-port "$PORT" "$@"
"$PYTHON_BIN" "$ROOT/scripts/autosimlab-container" ps --dashboard-port "$PORT" || true

URL="http://127.0.0.1:$PORT"
printf 'AutoSimLab container dashboard: %s\n' "$URL"
printf 'Use ./Stop AutoSimLab Container.command to stop the container stack.\n'

if [[ "$SHOULD_OPEN" != "1" ]] && command -v open >/dev/null 2>&1; then
  open "$URL" >/dev/null 2>&1 || true
fi
