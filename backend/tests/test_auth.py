from __future__ import annotations

from app.core.security import hash_password
from app.models.app_user import AppUser, UserRole

CSRF_HEADERS = {"X-Requested-With": "web"}


def _make_user(db_session, *, username="alice", password="s3cr3t-pass", role=UserRole.editor) -> AppUser:
    user = AppUser(
        username=username,
        password_hash=hash_password(password),
        display_name="測試使用者",
        role=role,
        is_active=True,
    )
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)
    return user


def test_login_wrong_password_rejected(client, db_session):
    _make_user(db_session, username="bob", password="correct-horse")
    resp = client.post(
        "/api/auth/login",
        json={"username": "bob", "password": "wrong"},
        headers=CSRF_HEADERS,
    )
    assert resp.status_code == 401


def test_login_without_csrf_header_rejected(client, db_session):
    _make_user(db_session, username="carol", password="correct-horse")
    resp = client.post("/api/auth/login", json={"username": "carol", "password": "correct-horse"})
    assert resp.status_code == 403


def test_login_success_sets_cookies_and_me_works(client, db_session):
    _make_user(db_session, username="dave", password="correct-horse", role=UserRole.admin)
    resp = client.post(
        "/api/auth/login",
        json={"username": "dave", "password": "correct-horse"},
        headers=CSRF_HEADERS,
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["username"] == "dave"
    assert body["role"] == "admin"
    assert "access_token" in resp.cookies
    assert "refresh_token" in resp.cookies

    me_resp = client.get("/api/auth/me")
    assert me_resp.status_code == 200
    assert me_resp.json()["username"] == "dave"


def test_refresh_rotates_token_and_old_one_stops_working(client, db_session):
    _make_user(db_session, username="erin", password="correct-horse")
    login_resp = client.post(
        "/api/auth/login",
        json={"username": "erin", "password": "correct-horse"},
        headers=CSRF_HEADERS,
    )
    old_refresh_cookie = login_resp.cookies.get("refresh_token")

    refresh_resp = client.post("/api/auth/refresh", headers=CSRF_HEADERS)
    assert refresh_resp.status_code == 200

    # Replay the old (now-revoked) refresh token: must be rejected, not silently honoured.
    client.cookies.set("refresh_token", old_refresh_cookie)
    replay_resp = client.post("/api/auth/refresh", headers=CSRF_HEADERS)
    assert replay_resp.status_code == 401


def test_logout_clears_cookies_and_me_then_fails(client, db_session):
    _make_user(db_session, username="frank", password="correct-horse")
    client.post(
        "/api/auth/login",
        json={"username": "frank", "password": "correct-horse"},
        headers=CSRF_HEADERS,
    )
    logout_resp = client.post("/api/auth/logout", headers=CSRF_HEADERS)
    assert logout_resp.status_code == 204

    me_resp = client.get("/api/auth/me")
    assert me_resp.status_code == 401


def test_inactive_user_cannot_login(client, db_session):
    user = _make_user(db_session, username="grace", password="correct-horse")
    user.is_active = False
    db_session.commit()
    resp = client.post(
        "/api/auth/login",
        json={"username": "grace", "password": "correct-horse"},
        headers=CSRF_HEADERS,
    )
    assert resp.status_code == 401
