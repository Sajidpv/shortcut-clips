#!/usr/bin/env bash
# Starts the worker (and web, if present). Ctrl-C stops both.
cd "$(dirname "$0")"
PIDS=()
cleanup() { trap - INT TERM EXIT; for p in "${PIDS[@]}"; do kill "$p" 2>/dev/null; done; wait 2>/dev/null; }
trap cleanup INT TERM EXIT
.venv/bin/python -m uvicorn worker.main:app --host 127.0.0.1 --port 8787 &
PIDS+=($!)
if [ -d web ]; then
  (cd web && exec npm run dev) &
  PIDS+=($!)
fi
wait
