#!/usr/bin/env bash
# One-time install when the codespace is created.
set -euo pipefail
cd "$(dirname "$0")/.."
sudo apt-get update && sudo apt-get install -y --no-install-recommends ffmpeg
python -m venv .venv
.venv/bin/pip install --no-cache-dir -r worker/requirements.txt
(cd web && npm ci && npm run build)
.venv/bin/python -m worker.fetch_models
echo "Setup done."
