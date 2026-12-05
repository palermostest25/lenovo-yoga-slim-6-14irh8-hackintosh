#!/bin/bash
set -uo pipefail
cd -- "$(dirname -- "$0")"
if ! command -v python3 >/dev/null; then
  echo 'Python 3 is needed to download Graphics. You can instead use the direct package link in README-FIRST.md.'
else
  python3 download_graphics.py
fi
read -r -p 'Press Return to close.'
