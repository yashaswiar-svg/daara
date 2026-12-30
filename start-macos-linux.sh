#!/bin/sh
set -eu
cd "$(dirname "$0")"
for py in .venv/bin/python python3.12 python3.13 python3.11 python3; do
  if command -v "$py" >/dev/null 2>&1; then
    exec "$py" launch.py
  fi
done
echo 'Install Python 3.12 and run this script again.' >&2
exit 1
