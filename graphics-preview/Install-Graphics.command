#!/bin/bash
set -euo pipefail
cd -- "$(dirname -- "$0")"
if ! command -v python3 >/dev/null; then
  echo 'Python 3.9+ is required (python.org or Xcode command line tools). Install it, then run again.'
  read -r -p 'Press Return to close.'
  exit 1
fi
python3 graphics.py "$@"
result=$?
if [ "$#" -eq 0 ]; then read -r -p 'Press Return to close.'; fi
exit "$result"
