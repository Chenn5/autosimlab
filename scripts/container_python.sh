#!/bin/bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
PROJECT_VENV_PYTHON="$ROOT/.venv/bin/python"
CONTAINER_VENV_ROOT="$ROOT/.container-venv"
CONTAINER_VENV_PYTHON="$CONTAINER_VENV_ROOT/bin/python"

python_has_yaml() {
  local python_bin="$1"
  "$python_bin" - <<'PY' >/dev/null 2>&1
import yaml
PY
}

bootstrap_container_python() {
  local system_python=""
  if command -v python3 >/dev/null 2>&1; then
    system_python="$(command -v python3)"
  fi

  if [[ -z "$system_python" ]]; then
    echo "No usable Python interpreter found." >&2
    echo "Install python3 or create $ROOT/.venv first." >&2
    exit 1
  fi

  if [[ ! -x "$CONTAINER_VENV_PYTHON" ]]; then
    "$system_python" -m venv "$CONTAINER_VENV_ROOT"
  fi

  if ! python_has_yaml "$CONTAINER_VENV_PYTHON"; then
    "$CONTAINER_VENV_PYTHON" -m pip install --disable-pip-version-check --quiet PyYAML
  fi

  printf '%s\n' "$CONTAINER_VENV_PYTHON"
}

if [[ -x "$PROJECT_VENV_PYTHON" ]] && python_has_yaml "$PROJECT_VENV_PYTHON"; then
  printf '%s\n' "$PROJECT_VENV_PYTHON"
  exit 0
fi

bootstrap_container_python
