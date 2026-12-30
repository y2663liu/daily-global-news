#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
python3 -m venv .venv
.venv/bin/python -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else "Python 3.10+ required")'
.venv/bin/python -m pip install -r requirements.txt
if [[ ! -e .env ]]; then
  (umask 077 && cp .env.example .env)
fi
echo "Ready. Try: bash run_once.sh --preview"
