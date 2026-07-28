#!/usr/bin/env bash
set -euo pipefail

PID_FILE="$(dirname "$0")/server.pid"
if [[ -f "$PID_FILE" ]]; then
  kill "$(cat "$PID_FILE")" 2>/dev/null || true
  rm -f "$PID_FILE"
fi
