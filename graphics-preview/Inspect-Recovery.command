#!/bin/bash
set -uo pipefail
cd -- "$(dirname -- "$0")"
if ! command -v python3 >/dev/null; then
  echo 'Python 3.9+ required. Use the same Python installation as the graphics installer.'
  read -r -p 'Press Return to close.'
  exit 1
fi
python3 graphics.py inspect "$@"
result=$?
if [ "$#" -eq 0 ]; then read -r -p 'Press Return to close.'; fi
exit "$result"
