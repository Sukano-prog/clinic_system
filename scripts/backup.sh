#!/usr/bin/env bash
set -euo pipefail

# 1. Go to your home directory (adjust if needed)
cd "$HOME"

# 2. Define the OneDrive destination
DEST="backup:LinuxHomeBackup"

echo "Starting OneDrive backup at $(date)"

# 3. Copy your specific project folders and documents
# We are explicitly naming the folders so it doesn't grab the Virtual Machines or 100GB of caches.
rclone copy clinic_system "$DEST/clinic_system" --exclude "venv/**" --exclude "**/venv/**" --exclude "**/__pycache__/**"
rclone copy clinic_backups "$DEST/clinic_backups"
rclone copy MtaaLink "$DEST/MtaaLink" --exclude "venv/**" --exclude "**/venv/**" --exclude "node_modules/**" --exclude "**/node_modules/**"
rclone copy Schoolsys "$DEST/Schoolsys" --exclude "venv/**" --exclude "**/venv/**" --exclude "node_modules/**"
rclone copy sokopulse-pos "$DEST/sokopulse-pos" --exclude "venv/**" --exclude "node_modules/**"
rclone copy sokopulse-mobile "$DEST/sokopulse-mobile" --exclude "node_modules/**"
rclone copy sokopulse-desktop "$DEST/sokopulse-desktop" --exclude "node_modules/**"
rclone copy studypal "$DEST/studypal" --exclude "venv/**" --exclude "node_modules/**"
rclone copy web "$DEST/web"
rclone copy web_templates "$DEST/web_templates"
rclone copy Documents "$DEST/Documents"
rclone copy Desktop "$DEST/Desktop"

# 4. Copy the standalone JSON and text files you have
rclone copy backup_supermarket.json.json "$DEST/"
rclone copy secret_keys.txt "$DEST/"
rclone copy sokopulse_backup_2026-10-26.json "$DEST/"
rclone copy lab_settings.json "$DEST/" 2>/dev/null || true

echo "Backup complete at $(date)"
