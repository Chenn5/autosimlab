#!/usr/bin/env bash
set -euo pipefail

if ! pgrep -x vpnd >/dev/null 2>&1; then
  /usr/bin/vpnd >/var/log/MotionPro/vpnd.log 2>&1 &
fi

sleep 1

exec "$@"
