#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
source venv/bin/activate
echo "Starting Elvicare Lab System on http://localhost:8000/"
echo "Open that URL in your browser. Press Ctrl+C to stop."
uvicorn app.main:app --host 127.0.0.1 --port 8000
