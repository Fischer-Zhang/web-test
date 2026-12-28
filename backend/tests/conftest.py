from __future__ import annotations

from functools import lru_cache
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete

from app.core.security import hash_password
from app.db.base import Base
from app.db.session import SessionLocal, engine
from app.main import app
from app.models.app_refresh_token import AppRefreshToken
from app.models.app_user import AppUser, UserRole

CSRF_HEADERS = {"X-Requested-With": "web"}


@pytest.fixture(scope="session", autouse=True)
def _create_app_tables():
    # Only ever creates the app_-prefixed tables (Base.metadata) against the
    # dev MySQL from docker-compose.dev.yml. Legacy param_store tables live
    # under a completely different metadata object (LegacyBase) that this
    # fixture never references, so it can't touch them even by accident.
    Base.metadata.create_all(engine)
    yield


@pytest.fixture(autouse=True)
def _clean_app_tables():
    yield
    with SessionLocal() as db:
        db.execute(delete(AppRefreshToken))
        db.execute(delete(AppUser))
        db.commit()


@pytest.fixture
def client() -> TestClient:
    return TestClient(app)


@pytest.fixture
def db_session():
    with SessionLocal() as db:
        yield db


@lru_cache
def _password_hash(password: str) -> str:
    """Argon2 is slow on purpose; hashing the same test password again for
    every test was a large part of the suite's running time. Logging in still
    verifies against it for real each time."""
    return hash_password(password)


def _login_as(client: TestClient, db_session, role: UserRole, display_name: str) -> TestClient:
    username = f"{role.value}_{uuid4().hex[:8]}"
    db_session.add(
        AppUser(
            username=username,
            password_hash=_password_hash("pw"),
            display_name=display_name,
            role=role,
            is_active=True,
        )
    )
    db_session.commit()
    resp = client.post("/api/auth/login", json={"username": username, "password": "pw"}, headers=CSRF_HEADERS)
    assert resp.status_code == 200
    return client


@pytest.fixture
def viewer_client(client: TestClient, db_session) -> TestClient:
    """A TestClient already logged in as a fresh, unique `viewer` account --
    for read-only endpoints, which any role can read."""
    return _login_as(client, db_session, UserRole.viewer, "唯讀測試")


@pytest.fixture
def editor_client(client: TestClient, db_session) -> TestClient:
    """A TestClient already logged in as a fresh, unique `editor` account --
    for endpoints that write data."""
    return _login_as(client, db_session, UserRole.editor, "編輯測試")


@pytest.fixture
def admin_client(client: TestClient, db_session) -> TestClient:
    """A TestClient already logged in as a fresh, unique `admin` account --
    for admin-only endpoints (e.g. /api/admin/users)."""
    return _login_as(client, db_session, UserRole.admin, "管理員測試")
