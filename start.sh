#!/bin/sh
set -eu
cd "$(dirname "$0")"
export PYTHONUTF8=1
if [ -n "${HELPDESK_PYTHON:-}" ]; then
  exec "$HELPDESK_PYTHON" lab.py "$@"
elif [ -x .venv/bin/python ]; then
  exec .venv/bin/python lab.py "$@"
elif command -v python3.14 >/dev/null 2>&1; then
  exec python3.14 lab.py "$@"
else
  exec python3 lab.py "$@"
fi
