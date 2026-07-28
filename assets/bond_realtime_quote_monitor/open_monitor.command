#!/bin/zsh
cd "$(dirname "$0")"

PORT=8810
URL="http://127.0.0.1:${PORT}"

if ! nc -z 127.0.0.1 "$PORT" >/dev/null 2>&1; then
  python3 -u server.py > server.log 2>&1 &
  echo $! > server.pid

  for _ in {1..50}; do
    nc -z 127.0.0.1 "$PORT" >/dev/null 2>&1 && break
    sleep 0.2
  done
fi

open "$URL"
