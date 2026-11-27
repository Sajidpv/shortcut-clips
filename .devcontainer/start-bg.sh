#!/usr/bin/env bash
# Runs on every codespace start: (re)launches worker + web in the background.
# Logs: /tmp/worker.log and /tmp/web.log
cd "$(dirname "$0")/.."
pkill -f ".devcontainer/run-app.sh" 2>/dev/null
pkill -f "uvicorn worker.main:app" 2>/dev/null
pkill -f "next start" 2>/dev/null
sleep 1
setsid nohup bash .devcontainer/run-app.sh > /tmp/run-app.log 2>&1 < /dev/null &
disown
echo "Shortcut Clips starting on port 3000 (logs: /tmp/worker.log, /tmp/web.log)"
