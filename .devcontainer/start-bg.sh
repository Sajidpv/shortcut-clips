#!/usr/bin/env bash
# Runs on every codespace start: launches the worker and the web app in the background.
# Logs: /tmp/worker.log and /tmp/web.log
cd "$(dirname "$0")/.."
pkill -f "uvicorn worker.main:app" 2>/dev/null
pkill -f "next start" 2>/dev/null
[ -d web/.next ] || (cd web && npm run build)
setsid nohup .venv/bin/python -m uvicorn worker.main:app --host 127.0.0.1 --port 8787 > /tmp/worker.log 2>&1 < /dev/null &
(cd web && setsid nohup npx --no-install next start -p 3000 > /tmp/web.log 2>&1 < /dev/null &)
echo "Shortcut Clips starting on port 3000 (logs: /tmp/worker.log, /tmp/web.log)"
