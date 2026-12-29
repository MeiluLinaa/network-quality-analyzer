#!/bin/zsh
set -e
cd "$(dirname "$0")"
../.venv/bin/python -m uvicorn app:app --host 127.0.0.1 --port 8000
