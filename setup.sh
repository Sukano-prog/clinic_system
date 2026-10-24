#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"

if ! command -v python3 >/dev/null; then
  echo "ERROR: python3 not installed. Run: sudo apt install -y python3 python3-venv"
  exit 1
fi

if [ ! -d venv ]; then
  echo "Creating venv..."
  python3 -m venv venv
fi

source venv/bin/activate
pip install --quiet --upgrade pip
pip install --quiet -r requirements.txt

if [ ! -f .env ]; then
  echo "ERROR: .env missing."
  echo "Copy .env.example to .env and fill:"
  echo "  cp .env.example .env"
  echo "  nano .env"
  echo ""
  echo "Then re-run ./setup.sh"
  exit 1
fi

chmod 600 .env
[ -f lab_settings.json ] && chmod 600 lab_settings.json
[ -f clinic_test.db ] && chmod 600 clinic_test.db

echo ""
echo "✅ Setup complete. Start the server:"
echo "    source venv/bin/activate"
echo "    uvicorn app.main:app --host 127.0.0.1 --port 8000"
echo ""
echo "Then open: http://localhost:8000/"
