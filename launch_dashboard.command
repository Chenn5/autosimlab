#!/bin/bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")" && pwd)"
cd "$ROOT"

VENV_PYTHON="$ROOT/.venv/bin/python"
CLI_SCRIPT="$ROOT/scripts/autosimlab"

if [[ ! -x "$VENV_PYTHON" ]]; then
  echo "AutoSimLab virtualenv not found at: $VENV_PYTHON" >&2
  echo "Run ./deploy_mac.command first." >&2
  exit 1
fi

exec "$VENV_PYTHON" "$CLI_SCRIPT" dashboard-session --open --close-vpn-on-exit "$@"
