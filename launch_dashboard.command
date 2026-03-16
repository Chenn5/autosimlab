#!/bin/bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")" && pwd)"
cd "$ROOT"

exec ./scripts/hpcctl dashboard-session --open "$@"
