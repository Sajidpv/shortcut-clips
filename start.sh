#!/usr/bin/env bash
# Kept for old habits: ./start.sh is the same as ./run.sh (all options are passed through).
exec "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/run.sh" "$@"
