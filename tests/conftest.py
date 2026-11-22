"""
Test fixtures for clinic_system.

Strategy:
  - Point DATABASE_URL at a throwaway SQLite file BEFORE importing app.main,
    so app.database.engine binds to the test DB (not the real one).
  - Use FastAPI's dependency_overrides for get_db so each test gets a fresh
    transaction we can roll back.
  - Mint JWTs directly with create_access_token — no /login round-trip needed.
"""
import os
import sys
from pathlib import Path

# --- 1. Force the test DB before anything imports app.database ---
TEST_DB_PATH = Path(__file__).parent / "test_clinic.db"
os.environ["DATABASE_URL"] = f"sqlite:///{TEST_DB_PATH}"

# Make sure repo root is on sys.path so `import app...` works
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

# --- 2. Now it's safe to import app ---
import pytest
from fastapi.testclient import TestClient

from app.database import Base, engine, SessionLocal
from app.main import app
from app.utils.auth import create_access_token, get_password_hash

# Ensure schema exists once for the session
Base.metadata.create_all(bind=engine)


@pytest.fixture(scope="session", autouse=True)
def _cleanup_db():
    """Drop the test DB file when the session ends."""
    yield
    engine.dispose()
    if TEST_DB_PATH.exists():
        TEST_DB_PATH.unlink()


@pytest.fixture
def db():
    """Fresh session per test. Rolls back at the end so tests don't leak state."""
    session = SessionLocal()
    try:
        yield session
    finally:
        session.rollback()
        session.close()


@pytest.fixture
def client(db):
    """TestClient with get_db overridden to use the test session."""
    from app.database import get_db as real_get_db

    def _override():
        try:
            yield db
        finally:
            pass  # db fixture handles close

    app.dependency_overrides[real_get_db] = _override
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()


@pytest.fixture
def tokens():
    """Real JWTs per role — mirrors exactly what /login produces."""
    def _make(sub, role):
        return create_access_token(data={"sub": sub, "role": role})

    return {
        "admin":          _make("admin@test.local",  "admin"),
        "receptionist":   _make("rec@test.local",    "receptionist"),
        "lab_technician": _make("lab@test.local",    "lab_technician"),
        "no_role":        _make("weird@test.local",  ""),
    }


@pytest.fixture
def admin_user(db):
    """A persisted admin — used by tests that need a real user in DB."""
    from app.main import User
    u = User(
        email="admin@test.local",
        password_hash=get_password_hash("AdminPass123!"),
        role="admin",
        is_active="true",
    )
    db.add(u)
    db.commit()
    db.refresh(u)
    yield u
    db.delete(u)
    db.commit()
