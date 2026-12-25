"""Pytest configuration with an isolated temporary SQLite DB and storage dir.

Guarantees that running the test suite NEVER touches backend/insightiq.db,
backend/uploads, or any configured Neon PostgreSQL database.
"""

import atexit
import os
import shutil
import sys
import tempfile
from pathlib import Path
from typing import Dict, Tuple

# Ensure `backend/` is on sys.path so `import app` works from any cwd.
BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

# Create isolated temp directory BEFORE importing app.config / app.database.
_TMP_DIR = tempfile.TemporaryDirectory(prefix="insightiq_sec_test_")
_TMP_PATH = Path(_TMP_DIR.name)
_TEST_DB_PATH = _TMP_PATH / "test_insightiq.db"
_TEST_STORAGE_DIR = _TMP_PATH / "uploads"
_TEST_STORAGE_DIR.mkdir(parents=True, exist_ok=True)


def _cleanup_tmp() -> None:
    try:
        _TMP_DIR.cleanup()
    except Exception:
        shutil.rmtree(_TMP_PATH, ignore_errors=True)


atexit.register(_cleanup_tmp)

# Override environment variables before any app module initializes Settings.
os.environ["DATABASE_URL"] = f"sqlite:///{_TEST_DB_PATH}"
os.environ["ALLOW_SQLITE_FALLBACK"] = "true"
os.environ["STORAGE_DIR"] = str(_TEST_STORAGE_DIR)
os.environ["APP_ENV"] = "development"
os.environ["JWT_SECRET"] = "test-suite-strong-jwt-secret-key-0123456789abcdef"
os.environ["ALLOW_DEV_RESET_TOKEN_DISPLAY"] = "false"
os.environ["SMTP_HOST"] = ""
os.environ["SMTP_FROM_EMAIL"] = ""
os.environ["ENABLE_HSTS"] = "false"
os.environ["TRUSTED_PROXY_HOSTS"] = ""

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.config import settings  # noqa: E402
from app.database import SessionLocal  # noqa: E402
from app.main import app  # noqa: E402
from app.models import Dataset  # noqa: E402
from app.routers import auth as auth_router  # noqa: E402

# Sanity check: ensure we are strictly pointed at the temp SQLite DB & storage.
assert str(_TEST_DB_PATH) in settings.resolved_database_url, (
    f"Test DB isolation broken: {settings.resolved_database_url}"
)
assert Path(settings.STORAGE_DIR).resolve() == _TEST_STORAGE_DIR.resolve(), (
    f"Test storage isolation broken: {settings.STORAGE_DIR}"
)


@pytest.fixture(scope="session")
def tmp_storage_dir() -> Path:
    return _TEST_STORAGE_DIR


@pytest.fixture(scope="session")
def client():
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture(autouse=True)
def _reset_auth_rate_limiter():
    auth_router.reset_rate_limiter()
    yield
    auth_router.reset_rate_limiter()


def register_or_login_user(
    client: TestClient,
    email: str,
    password: str = "StrongPassw0rd!2026",
    full_name: str = "Test User",
) -> Tuple[str, Dict[str, str], Dict]:
    """Register a user (or log in if already present) and return (token, headers, user_dict)."""
    resp = client.post(
        "/api/auth/register",
        json={"email": email, "password": password, "full_name": full_name},
    )
    if resp.status_code == 409:
        resp = client.post(
            "/api/auth/login",
            json={"email": email, "password": password},
        )
    assert resp.status_code in (200, 201), f"Auth failed ({resp.status_code}): {resp.text}"
    data = resp.json()
    token = data["access_token"]
    return token, {"Authorization": f"Bearer {token}"}, data["user"]


@pytest.fixture()
def user_a(client: TestClient) -> Dict:
    token, headers, user = register_or_login_user(
        client,
        email="alice.sec@example.com",
        password="AliceStrongPassword!123",
        full_name="Alice Tester",
    )
    return {"token": token, "headers": headers, "user": user, "password": "AliceStrongPassword!123"}


@pytest.fixture()
def user_b(client: TestClient) -> Dict:
    token, headers, user = register_or_login_user(
        client,
        email="bob.sec@example.com",
        password="BobStrongPassword!456",
        full_name="Bob Tester",
    )
    return {"token": token, "headers": headers, "user": user, "password": "BobStrongPassword!456"}


@pytest.fixture()
def sample_dataset_id(client: TestClient) -> str:
    """Return the ID of a seeded public sample dataset."""
    db = SessionLocal()
    try:
        ds = db.query(Dataset).filter(Dataset.is_sample == True).first()  # noqa: E712
        assert ds is not None, "Expected at least one seeded sample dataset."
        return ds.id
    finally:
        db.close()
