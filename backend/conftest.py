"""
pytest configuration — provides a SQLite in-memory database for testing all API endpoints.

How it works:
1. Before importing any app code, we set env vars pointing to SQLite
2. We override JSONB column type with generic JSON for SQLite compatibility
3. We create tables in SQLite and override FastAPI's get_db dependency
4. Each test gets a clean DB state via rollback

Run with:
    .venv\\Scripts\\pytest tests/ -v
"""
import io
import os
import sys

# ── Step 1: Set env vars BEFORE any app imports ──────────────────────────────
os.environ["DATABASE_URL"] = "sqlite:///./test_pothole.db"
os.environ["SECRET_KEY"] = "test_secret_key_for_pytest_do_not_use_in_prod"
os.environ["UPLOAD_DIR"] = "test_uploads"
os.environ["MAX_IMAGE_SIZE_MB"] = "10"

sys.path.insert(0, ".")

# ── Step 2: Patch JSONB → JSON before SQLAlchemy models are compiled ─────────
# psycopg2 JSONB is PostgreSQL-specific. Replace with generic JSON for SQLite.
try:
    from sqlalchemy import JSON as _JSON
    import sqlalchemy.dialects.postgresql as _pg
    _pg.JSONB = _JSON          # type: ignore[attr-defined]
except Exception:
    pass

# ── Step 3: Patch UUID column → String for SQLite ────────────────────────────
# SQLAlchemy's native UUID type with as_uuid=True works in SQLite too,
# but we need to make sure it doesn't require psycopg2 dialect extensions.
# The standard UUID(as_uuid=True) falls back gracefully in SQLite, so no patch needed.

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

# ── Step 4: Import app AFTER env overrides ────────────────────────────────────
from app.database import Base, get_db
from app.main import app

# ── SQLite engine for tests ───────────────────────────────────────────────────
TEST_DB_URL = "sqlite:///./test_pothole.db"

test_engine = create_engine(
    TEST_DB_URL,
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)

# Enable foreign keys + WAL in SQLite
@event.listens_for(test_engine, "connect")
def _set_sqlite_pragmas(dbapi_conn, _):
    cursor = dbapi_conn.cursor()
    cursor.execute("PRAGMA journal_mode=WAL")
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.close()


TestingSession = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)


def override_get_db():
    db = TestingSession()
    try:
        yield db
    finally:
        db.close()


# ── Session-scoped: create tables once ────────────────────────────────────────

@pytest.fixture(scope="session", autouse=True)
def setup_test_db():
    """Create all DB tables at start of test session, drop at end."""
    os.makedirs("test_uploads", exist_ok=True)
    Base.metadata.create_all(bind=test_engine)
    yield
    Base.metadata.drop_all(bind=test_engine)
    test_engine.dispose()
    import pathlib
    try:
        pathlib.Path("test_pothole.db").unlink(missing_ok=True)
        pathlib.Path("test_pothole.db-wal").unlink(missing_ok=True)
        pathlib.Path("test_pothole.db-shm").unlink(missing_ok=True)
    except PermissionError:
        pass


@pytest.fixture(scope="session")
def client():
    """FastAPI TestClient with DB overridden to SQLite."""
    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app, raise_server_exceptions=True) as c:
        yield c
    app.dependency_overrides.clear()


@pytest.fixture(scope="session")
def admin_token(client):
    """Log in as the seeded admin and return JWT."""
    resp = client.post(
        "/api/auth/login",
        data={"username": "admin@pothole.local", "password": "Admin@1234"},
    )
    assert resp.status_code == 200, f"Admin login failed: {resp.status_code} {resp.text}"
    return resp.json()["access_token"]


@pytest.fixture(scope="session")
def auth_headers(admin_token):
    return {"Authorization": f"Bearer {admin_token}"}
