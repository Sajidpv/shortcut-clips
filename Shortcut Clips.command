#!/bin/bash
# Double-click this file to set up and start Shortcut Clips (it opens in Terminal).
cd "$(dirname "$0")" || exit 1
./run.sh "$@"
code=$?
echo
if [ $code -ne 0 ]; then
  echo "Shortcut Clips stopped with an error (code $code). Read the message above, fix it, then double-click again."
fi
read -n 1 -s -r -p "Press any key to close this window..."
echo
