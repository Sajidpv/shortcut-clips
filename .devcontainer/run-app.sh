#!/usr/bin/env bash
# Keeps the worker and the web app running; restarts either if it exits.
cd "$(dirname "$0")/.."
[ -d web/.next ] || (cd web && npm run build)
keep() { # keep <log> <cmd...>
  local log=$1; shift
  while true; do
    echo "[$(date -u +%T)] starting: $*" >> "$log"
    "$@" >> "$log" 2>&1 < /dev/null
    echo "[$(date -u +%T)] exited ($?), restarting in 3s" >> "$log"
    sleep 3
  done
}
keep /tmp/worker.log .venv/bin/python -m uvicorn worker.main:app --host 127.0.0.1 --port 8787 &
(cd web && keep /tmp/web.log ./node_modules/.bin/next start -p 3000) &
wait
