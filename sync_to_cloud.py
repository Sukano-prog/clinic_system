"""
One-way sync: local SQLite -> remote Postgres.
Run: DATABASE_URL_LOCAL=... DATABASE_URL_REMOTE=... python sync_to_cloud.py

Safe to run repeatedly (idempotent via upsert).
"""
import os, sys, logging
from datetime import datetime
from sqlalchemy import create_engine, MetaData, select, text
from sqlalchemy.orm import sessionmaker

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("sync")

LOCAL_URL = os.getenv("DATABASE_URL_LOCAL", "sqlite:///./clinic_test.db")
REMOTE_URL = os.getenv("DATABASE_URL_REMOTE")

if not REMOTE_URL:
    log.error("DATABASE_URL_REMOTE not set. Example: postgresql://user:pass@host/db")
    sys.exit(1)

local_engine = create_engine(LOCAL_URL, connect_args={"check_same_thread": False} if LOCAL_URL.startswith("sqlite") else {})
remote_engine = create_engine(REMOTE_URL, pool_pre_ping=True)

LocalSession = sessionmaker(bind=local_engine)
RemoteSession = sessionmaker(bind=remote_engine)

# Import your models so metadata knows the schema
from app.database import Base
from app.models.patient import Patient
from app.models.test import Test
from app.models.invoice import Invoice, InvoiceItem
from app.models.result import Result

TABLES_IN_ORDER = [Patient, Test, Invoice, InvoiceItem, Result]

def upsert_table(model, local_sess, remote_sess):
    """Copy all rows from local table to remote, update if id exists."""
    table = model.__table__
    rows = local_sess.execute(select(table)).mappings().all()
    if not rows:
        log.info(f"  {table.name}: 0 rows (skip)")
        return 0

    updated = 0
    for row in rows:
        row_dict = dict(row)
        pk_col = list(table.primary_key.columns)[0].name
        pk_val = row_dict[pk_col]

        existing = remote_sess.execute(
            select(table).where(table.c[pk_col] == pk_val)
        ).first()

        if existing:
            # update non-PK columns
            remote_sess.execute(
                table.update().where(table.c[pk_col] == pk_val).values(**row_dict)
            )
            updated += 1
        else:
            remote_sess.execute(table.insert().values(**row_dict))
            updated += 1
    remote_sess.commit()
    log.info(f"  {table.name}: {updated} rows synced")
    return updated

def main():
    log.info("Starting sync: %s -> %s", LOCAL_URL.split("://")[0], REMOTE_URL.split("://")[0])

    # ensure remote schema exists
    Base.metadata.create_all(bind=remote_engine)

    local_sess = LocalSession()
    remote_sess = RemoteSession()
    total = 0
    try:
        for model in TABLES_IN_ORDER:
            total += upsert_table(model, local_sess, remote_sess)
        log.info("Sync complete. %d rows upserted.", total)
    except Exception as e:
        remote_sess.rollback()
        log.exception("Sync failed: %s", e)
        sys.exit(1)
    finally:
        local_sess.close()
        remote_sess.close()

if __name__ == "__main__":
    main()
