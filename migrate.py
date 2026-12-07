from app.database import engine
from sqlalchemy import text

def run_migration():
    with engine.connect() as conn:
        try:
            # Add the paid_at column if it doesn't exist
            conn.execute(text("ALTER TABLE invoices ADD COLUMN paid_at TIMESTAMP WITH TIME ZONE"))
            conn.commit()
            print("✅ Successfully added paid_at column to invoices table.")
        except Exception as e:
            # If it already exists, Postgres throws an error. We catch it and ignore.
            if "already exists" in str(e):
                print("ℹ️ Column paid_at already exists. Skipping.")
            else:
                print(f"❌ Migration error: {e}")

if __name__ == "__main__":
    run_migration()
