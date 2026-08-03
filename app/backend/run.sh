#!/usr/bin/env bash
# Run the RadicalGraph MVP locally.
set -euo pipefail
cd "$(dirname "$0")"
python3 -m pip install -r requirements.txt
exec uvicorn radicalgraph.api:app --reload --host 127.0.0.1 --port 8000
