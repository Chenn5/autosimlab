#!/bin/bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")" && pwd)"
cd "$ROOT"

exec ./scripts/autosimlab dashboard-session --open --close-vpn-on-exit "$@"
