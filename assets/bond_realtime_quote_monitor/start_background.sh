#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")"
nohup python3 -u server.py "$@" > server.log 2>&1 &
echo $! > server.pid
echo "Bond realtime quote monitor started: http://127.0.0.1:8810"
