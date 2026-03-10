#!/usr/bin/env bash
set -euo pipefail

if [ ! -f .env ]; then
  cp .env.example .env
  echo "Created .env from .env.example"
fi

python3 -m pip install -r requirements.txt

echo "Bootstrap completed. Next: edit .env and run 'python3 -m src.main'"
