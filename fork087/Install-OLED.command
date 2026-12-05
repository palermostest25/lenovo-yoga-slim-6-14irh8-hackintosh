#!/bin/bash
set -uo pipefail
cd -- "$(dirname -- "$0")"
python3 install_oled.py "$@"
result=$?
read -r -p 'Press Return to close.'
exit "$result"
