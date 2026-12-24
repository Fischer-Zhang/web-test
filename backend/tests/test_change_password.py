"""POST /api/auth/change-password."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.core.constants import MAX_FAILED_LOGIN_ATTEMPTS
from app.main import app
from app.models.app_user import AppUser
from tests.conftest import CSRF_HEADERS
from tests.test_auth import _login, _make_user, _reload

OLD, NEW = "old-password", "brand-new-password"


@pytest.fixture
def user(db_session) -> AppUser:
    return _make_user(db_session, username="erika", password=OLD)


def _change(client, current: str, new: str):
    return client.post(
        "/api/auth/change-password",
        json={"current_password": current, "new_password": new},
        headers=CSRF_HEADERS,
    )


def _errors(resp) -> list[str]:
    assert resp.status_code == 422, resp.text
    return resp.json()["detail"]["errors"]


def test_changes_it_and_stays_logged_in_here_but_nowhere_else(client, user):
    other_device = TestClient(app)
    assert _login(other_device, "erika", OLD).status_code == 200
    assert _login(client, "erika", OLD).status_code == 200
    token_before = client.cookies.get("access_token")

    resp = _change(client, OLD, NEW)
    assert resp.status_code == 200, resp.text
    assert resp.json()["username"] == "erika"

    # Here: a new session, which can also be renewed.
    assert client.cookies.get("access_token") != token_before
    assert client.get("/api/auth/me").status_code == 200
    assert client.post("/api/auth/refresh", headers=CSRF_HEADERS).status_code == 200
    # Elsewhere: over, and not renewable either.
    assert other_device.get("/api/auth/me").status_code == 401
    assert other_device.post("/api/auth/refresh", headers=CSRF_HEADERS).status_code == 401
    # Nor does a copy of the old token work any more.
    replay = TestClient(app, cookies={"access_token": token_before})
    assert replay.get("/api/auth/me").status_code == 401

    assert _login(TestClient(app), "erika", OLD).status_code == 401
    assert _login(TestClient(app), "erika", NEW).status_code == 200


def test_a_new_password_has_to_be_long_enough_and_new(client, db_session, user):
    _login(client, "erika", OLD)
    assert _errors(_change(client, OLD, "short")) == ["‧新密碼至少要 8 個字"]
    assert _errors(_change(client, OLD, OLD)) == ["‧新密碼不可以和目前的密碼相同"]
    # The current one isn't even looked at then, so it doesn't count as a try.
    assert _errors(_change(client, "wrong", "short")) == ["‧新密碼至少要 8 個字"]
    assert _reload(db_session, user).failed_login_attempts == 0
    assert _login(TestClient(app), "erika", OLD).status_code == 200


def test_wrong_current_passwords_count_towards_the_lockout(client, db_session, user):
    """Otherwise an unlocked computer is a place to guess the password."""
    _login(client, "erika", OLD)
    for _ in range(MAX_FAILED_LOGIN_ATTEMPTS - 1):
        # Not a 401: the page would take that for an expired session.
        assert _errors(_change(client, "wrong", NEW)) == ["‧目前的密碼不正確"]
    assert "鎖定" in _errors(_change(client, "wrong", NEW))[0]
    # Locked now: even the right one is refused, here and at the login page.
    assert "鎖定" in _errors(_change(client, OLD, NEW))[0]
    assert _login(TestClient(app), "erika", OLD).status_code == 401
    assert _reload(db_session, user).locked_until is not None
    # Being logged in already is not affected.
    assert client.get("/api/auth/me").status_code == 200


def test_getting_it_right_resets_the_count(client, db_session, user):
    _login(client, "erika", OLD)
    _change(client, "wrong", NEW)
    assert _reload(db_session, user).failed_login_attempts == 1
    assert _change(client, OLD, NEW).status_code == 200
    assert _reload(db_session, user).failed_login_attempts == 0


def test_needs_a_login_and_the_csrf_header(client, user):
    assert _change(client, OLD, NEW).status_code == 401
    _login(client, "erika", OLD)
    body = {"current_password": OLD, "new_password": NEW}
    assert client.post("/api/auth/change-password", json=body).status_code == 403


def test_last_login_is_on_the_same_clock_as_every_other_time(client, db_session, user):
    """It was written in UTC while created_at & co. use the database's clock,
    so 使用者管理 showed it 8 hours early."""
    _login(client, "erika", OLD)
    db_session.rollback()
    seconds = db_session.execute(
        text("SELECT TIMESTAMPDIFF(SECOND, last_login_at, NOW()) FROM app_users WHERE id = :id"),
        {"id": user.id},
    ).scalar_one()
    assert 0 <= seconds < 30
