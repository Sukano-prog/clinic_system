#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
DEST="${HOME}/clinic_backups"
mkdir -p "$DEST"
STAMP=$(date +%Y%m%d_%H%M%S)

# SQLite-safe backup (works while server is running)
sqlite3 clinic_test.db ".backup $DEST/clinic_${STAMP}.db" 2>/dev/null \
  || cp clinic_test.db "$DEST/clinic_${STAMP}.db"

# Reports archive
tar czf "$DEST/reports_${STAMP}.tgz" reports/ 2>/dev/null || true

# Settings
cp lab_settings.json "$DEST/lab_settings_${STAMP}.json" 2>/dev/null || true

# Keep 30 days
find "$DEST" -name "clinic_*.db"      -mtime +30 -delete
find "$DEST" -name "reports_*.tgz"    -mtime +30 -delete
find "$DEST" -name "lab_settings_*"   -mtime +30 -delete

echo "Backup: $DEST/clinic_${STAMP}.db"
