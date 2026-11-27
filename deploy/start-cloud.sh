#!/usr/bin/env bash
# Runs the worker (127.0.0.1:8787, private) and the web app (0.0.0.0:7860, public). Exits if either dies.
set -u
cd "$(dirname "$0")/.."
export WORKER_URL="${WORKER_URL:-http://127.0.0.1:8787}"

python -m uvicorn worker.main:app --host 127.0.0.1 --port 8787 &
WORKER_PID=$!
(cd web && exec npx --no-install next start -H 0.0.0.0 -p "${PORT:-7860}") &
WEB_PID=$!

trap 'kill $WORKER_PID $WEB_PID 2>/dev/null' TERM INT
wait -n "$WORKER_PID" "$WEB_PID"
code=$?
echo "A process exited (code $code); shutting down so the Space restarts." >&2
kill "$WORKER_PID" "$WEB_PID" 2>/dev/null
wait
exit "$code"
