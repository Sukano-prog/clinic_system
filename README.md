# Elvicare Lab System

Local lab management: patients, tests, results, invoices, PDF reports.

## First-time setup (one time)

    sudo apt install -y python3 python3-venv sqlite3
    git clone <this-repo> ~/clinic_system
    cd ~/clinic_system
    cp .env.example .env
    nano .env          # fill JWT_SECRET and ADMIN_PASSWORD_HASH
    ./setup.sh

To generate a bcrypt hash for a password:

    source venv/bin/activate
    python -c "from passlib.context import CryptContext; print(CryptContext(schemes=['bcrypt']).hash('YOUR_PASSWORD'))"

## Run

    cd ~/clinic_system
    ./run.sh

Open http://localhost:8000/ in a browser.

## Daily backup

Installed via cron at 2 AM. Files go to `~/clinic_backups/`.
Manual backup:

    ~/clinic_system/scripts/backup.sh

Restore from a backup:

    cp ~/clinic_backups/clinic_YYYYMMDD_HHMMSS.db ~/clinic_system/clinic_test.db
    # then restart run.sh

## Files

- `clinic_test.db`    — SQLite database (patient data, results, invoices)
- `reports/`          — Generated PDF reports
- `lab_settings.json` — Lab name / phone / doctor shown on reports
- `.env`              — Secrets (NEVER commit, NEVER share)
- `app/`              — Backend (FastAPI + SQLAlchemy)
- `app/frontend/`     — Frontend (single index.html + assets)

## Troubleshooting

**"port 8000 in use"** — old process still running:

    fuser -k 8000/tcp

**"Invalid credentials"** — regenerate the hash and update `.env` (or the fallback in `app/main.py`):

    source venv/bin/activate
    python -c "from passlib.context import CryptContext; print(CryptContext(schemes=['bcrypt']).hash('NEWPASSWORD'))"
    # paste into .env as ADMIN_PASSWORD_HASH=...
    # restart run.sh

**Lost password** — same as above.

## Backup retention

30 days. Older files auto-deleted by `scripts/backup.sh`.
