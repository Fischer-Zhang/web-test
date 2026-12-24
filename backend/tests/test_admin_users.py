from __future__ import annotations

import threading
import time
from uuid import uuid4

from app.core.constants import MAX_FAILED_LOGIN_ATTEMPTS
from app.core.security import hash_password
from app.db.session import SessionLocal
from app.models.app_refresh_token import AppRefreshToken
from app.models.app_user import AppUser, UserRole
from app.schemas.admin_user import AdminUserUpdateRequest
from app.services.admin_users import AdminUserValidationError, _locked_active_admin_ids, update_user

CSRF_HEADERS = {"X-Requested-With": "web"}


def _unique_username(prefix: str) -> str:
    return f"{prefix}-{uuid4().hex[:8]}"


def test_list_requires_login(client):
    resp = client.get("/api/admin/users")
    assert resp.status_code == 401


def test_viewer_and_editor_forbidden(viewer_client, editor_client):
    for c in (viewer_client, editor_client):
        assert c.get("/api/admin/users").status_code == 403
        assert (
            c.post(
                "/api/admin/users",
                json={"username": "x", "password": "StrongPass1", "display_name": "x"},
                headers=CSRF_HEADERS,
            ).status_code
            == 403
        )


def test_create_list_and_duplicate_conflict(admin_client):
    username = _unique_username("newuser")
    create_resp = admin_client.post(
        "/api/admin/users",
        json={"username": username, "password": "StrongPass1", "display_name": "新帳號", "role": "editor"},
        headers=CSRF_HEADERS,
    )
    assert create_resp.status_code == 201
    body = create_resp.json()
    assert body["username"] == username
    assert body["role"] == "editor"
    assert body["is_active"] is True

    list_resp = admin_client.get("/api/admin/users")
    assert any(u["username"] == username for u in list_resp.json())

    dup_resp = admin_client.post(
        "/api/admin/users",
        json={"username": username, "password": "StrongPass1", "display_name": "重複", "role": "viewer"},
        headers=CSRF_HEADERS,
    )
    assert dup_resp.status_code == 409
    assert dup_resp.json()["detail"] == {"reason": "duplicate", "message": f"帳號「{username}」已存在"}


def test_update_role_display_name_and_password(admin_client, db_session):
    username = _unique_username("newuser")
    create_resp = admin_client.post(
        "/api/admin/users",
        json={"username": username, "password": "StrongPass1", "display_name": "原名", "role": "viewer"},
        headers=CSRF_HEADERS,
    )
    user_id = create_resp.json()["id"]

    update_resp = admin_client.put(
        f"/api/admin/users/{user_id}",
        json={"display_name": "改過的名字", "role": "editor", "password": "NewStrongPass2"},
        headers=CSRF_HEADERS,
    )
    assert update_resp.status_code == 200
    body = update_resp.json()
    assert body["display_name"] == "改過的名字"
    assert body["role"] == "editor"

    # Password was actually changed (can't check via the API, so look at the
    # hash directly) -- and the old password no longer verifies.
    from app.core.security import verify_password

    db_session.expire_all()
    user = db_session.get(AppUser, user_id)
    assert verify_password("NewStrongPass2", user.password_hash)
    assert not verify_password("StrongPass1", user.password_hash)


def test_update_unknown_user_404s(admin_client):
    resp = admin_client.put("/api/admin/users/999999999", json={"display_name": "x"}, headers=CSRF_HEADERS)
    assert resp.status_code == 404


def test_admin_cannot_change_own_role_or_active_status(admin_client):
    me = admin_client.get("/api/auth/me").json()

    role_resp = admin_client.put(
        f"/api/admin/users/{me['id']}", json={"role": "viewer"}, headers=CSRF_HEADERS
    )
    assert role_resp.status_code == 422
    assert "自己" in role_resp.json()["detail"]["errors"][0]

    active_resp = admin_client.put(
        f"/api/admin/users/{me['id']}", json={"is_active": False}, headers=CSRF_HEADERS
    )
    assert active_resp.status_code == 422

    # Changing one's own display name (not role/active) is still fine.
    name_resp = admin_client.put(
        f"/api/admin/users/{me['id']}", json={"display_name": "新名字"}, headers=CSRF_HEADERS
    )
    assert name_resp.status_code == 200


def test_deactivating_another_admin_succeeds_when_acting_admin_stays_active(admin_client):
    username = _unique_username("otheradmin")
    create_resp = admin_client.post(
        "/api/admin/users",
        json={
            "username": username,
            "password": "StrongPass1",
            "display_name": "另一位管理員",
            "role": "admin",
        },
        headers=CSRF_HEADERS,
    )
    other_id = create_resp.json()["id"]

    resp = admin_client.put(f"/api/admin/users/{other_id}", json={"is_active": False}, headers=CSRF_HEADERS)
    assert resp.status_code == 200
    assert resp.json()["is_active"] is False


def test_last_active_admin_guard_at_service_level(db_session):
    """Not reachable through the live API as things stand today: the
    self-guard above already blocks the one scenario that could truly zero
    out active admins (the sole admin touching their own role/is_active),
    and any OTHER caller must itself be an active admin to pass
    require_role(admin) in the first place, so it's always counted as the
    'other' remaining admin. Kept as defence-in-depth (e.g. for a future
    bulk-action code path) -- exercised directly at the service layer so
    the logic itself stays covered even though no HTTP test can reach it.
    """
    only_admin = AppUser(
        username=_unique_username("onlyadmin"),
        password_hash=hash_password("pw"),
        display_name="唯一管理員",
        role=UserRole.admin,
        is_active=True,
    )
    actor = AppUser(
        username=_unique_username("actor"),
        password_hash=hash_password("pw"),
        display_name="操作者",
        role=UserRole.editor,
        is_active=True,
    )
    db_session.add_all([only_admin, actor])
    db_session.commit()

    try:
        update_user(
            db_session, only_admin.id, AdminUserUpdateRequest(is_active=False), acting_user_id=actor.id
        )
        raise AssertionError("expected AdminUserValidationError")
    except AdminUserValidationError as exc:
        assert any("唯一" in e for e in exc.errors)


def test_deactivating_revokes_active_refresh_tokens(admin_client, db_session):
    username = _unique_username("newuser")
    create_resp = admin_client.post(
        "/api/admin/users",
        json={"username": username, "password": "StrongPass1", "display_name": "新帳號", "role": "viewer"},
        headers=CSRF_HEADERS,
    )
    user_id = create_resp.json()["id"]

    from fastapi.testclient import TestClient

    from app.main import app

    other_client = TestClient(app)
    other_client.post(
        "/api/auth/login", json={"username": username, "password": "StrongPass1"}, headers=CSRF_HEADERS
    )

    admin_client.put(f"/api/admin/users/{user_id}", json={"is_active": False}, headers=CSRF_HEADERS)

    db_session.expire_all()
    tokens = db_session.query(AppRefreshToken).filter(AppRefreshToken.user_id == user_id).all()
    assert tokens
    assert all(t.revoked_at is not None for t in tokens)


def test_revoke_sessions_endpoint(admin_client, db_session):
    username = _unique_username("newuser")
    create_resp = admin_client.post(
        "/api/admin/users",
        json={"username": username, "password": "StrongPass1", "display_name": "新帳號", "role": "viewer"},
        headers=CSRF_HEADERS,
    )
    user_id = create_resp.json()["id"]

    from fastapi.testclient import TestClient

    from app.main import app

    other_client = TestClient(app)
    other_client.post(
        "/api/auth/login", json={"username": username, "password": "StrongPass1"}, headers=CSRF_HEADERS
    )

    resp = admin_client.post(f"/api/admin/users/{user_id}/revoke-sessions", headers=CSRF_HEADERS)
    assert resp.status_code == 204

    db_session.expire_all()
    tokens = db_session.query(AppRefreshToken).filter(AppRefreshToken.user_id == user_id).all()
    assert tokens
    assert all(t.revoked_at is not None for t in tokens)


def _create_and_login_target(admin_client, db_session):
    """An account created through the admin API, logged in from its own
    separate browser. Returns (user_id, target_client, access_token_cookie)."""
    from fastapi.testclient import TestClient

    from app.main import app

    username = _unique_username("target")
    create_resp = admin_client.post(
        "/api/admin/users",
        json={"username": username, "password": "StrongPass1", "display_name": "目標帳號", "role": "editor"},
        headers=CSRF_HEADERS,
    )
    user_id = create_resp.json()["id"]
    target = TestClient(app)
    login = target.post(
        "/api/auth/login", json={"username": username, "password": "StrongPass1"}, headers=CSRF_HEADERS
    )
    assert login.status_code == 200
    return user_id, target, login.cookies.get("access_token")


def test_revoke_sessions_kills_an_already_issued_access_token_immediately(admin_client, db_session):
    """The audit finding: 強制登出 used to revoke only the refresh tokens, so
    the target's access token kept working for up to ~20 more minutes -- the
    very window in which an admin reacting to a compromised account needs it
    to be dead."""
    user_id, target, token = _create_and_login_target(admin_client, db_session)
    assert target.get("/api/auth/me").status_code == 200

    resp = admin_client.post(f"/api/admin/users/{user_id}/revoke-sessions", headers=CSRF_HEADERS)
    assert resp.status_code == 204

    # Both the browser's own copy and a stolen copy of the very same token.
    assert target.get("/api/auth/me").status_code == 401
    from fastapi.testclient import TestClient

    from app.main import app

    thief = TestClient(app)
    thief.cookies.set("access_token", token)
    assert thief.get("/api/auth/me").status_code == 401

    # And it cannot quietly renew: the refresh token is gone too.
    assert target.post("/api/auth/refresh", headers=CSRF_HEADERS).status_code == 401


def test_revoked_user_can_log_in_again_with_the_password(admin_client, db_session):
    """強制登出 ends sessions; it is not a ban. The account itself stays usable."""
    user_id, target, _ = _create_and_login_target(admin_client, db_session)
    admin_client.post(f"/api/admin/users/{user_id}/revoke-sessions", headers=CSRF_HEADERS)

    username = next(u["username"] for u in admin_client.get("/api/admin/users").json() if u["id"] == user_id)
    relogin = target.post(
        "/api/auth/login", json={"username": username, "password": "StrongPass1"}, headers=CSRF_HEADERS
    )
    assert relogin.status_code == 200
    assert target.get("/api/auth/me").status_code == 200


def test_a_password_reset_ends_the_lockout_and_every_session(admin_client, db_session):
    user_id, target, _ = _create_and_login_target(admin_client, db_session)
    username = target.get("/api/auth/me").json()["username"]

    def log_in(password: str) -> int:
        body = {"username": username, "password": password}
        return target.post("/api/auth/login", json=body, headers=CSRF_HEADERS).status_code

    for _ in range(MAX_FAILED_LOGIN_ATTEMPTS):
        assert log_in("wrong") == 401
    assert log_in("StrongPass1") == 401  # locked by now
    assert target.get("/api/auth/me").status_code == 200

    resp = admin_client.put(
        f"/api/admin/users/{user_id}", json={"password": "NewStrongPass2"}, headers=CSRF_HEADERS
    )
    assert resp.status_code == 200
    assert target.get("/api/auth/me").status_code == 401
    assert target.post("/api/auth/refresh", headers=CSRF_HEADERS).status_code == 401
    assert log_in("NewStrongPass2") == 200


def test_resetting_ones_own_password_keeps_one_logged_in(admin_client):
    me = admin_client.get("/api/auth/me").json()
    resp = admin_client.put(
        f"/api/admin/users/{me['id']}", json={"password": "NewStrongPass2"}, headers=CSRF_HEADERS
    )
    assert resp.status_code == 200
    assert admin_client.get("/api/auth/me").status_code == 200


def test_deactivating_kills_an_already_issued_access_token_immediately(admin_client, db_session):
    user_id, target, _ = _create_and_login_target(admin_client, db_session)
    assert target.get("/api/auth/me").status_code == 200

    admin_client.put(f"/api/admin/users/{user_id}", json={"is_active": False}, headers=CSRF_HEADERS)

    assert target.get("/api/auth/me").status_code == 401


def test_cannot_revoke_own_sessions(admin_client):
    me = admin_client.get("/api/auth/me").json()
    resp = admin_client.post(f"/api/admin/users/{me['id']}/revoke-sessions", headers=CSRF_HEADERS)
    assert resp.status_code == 422


def test_blank_username_and_display_name_rejected(admin_client):
    resp = admin_client.post(
        "/api/admin/users",
        json={"username": "   ", "password": "StrongPass1", "display_name": "   "},
        headers=CSRF_HEADERS,
    )
    assert resp.status_code == 422


def test_locked_active_admin_ids_blocks_a_concurrent_transaction(db_session):
    """Regression test for a race found during adversarial review: an
    earlier version excluded the target from the locked row set
    (`WHERE id != :target FOR UPDATE`), so two requests each deactivating a
    *different* one of exactly two active admins locked disjoint rows and
    never blocked each other -- both could pass and zero out the active
    admins. This exercises the actual locking mechanism the fix relies on
    directly: a second session's lock attempt must genuinely block until
    the first session releases it.
    """
    a = AppUser(
        username=_unique_username("lockA"),
        password_hash=hash_password("pw"),
        display_name="A",
        role=UserRole.admin,
        is_active=True,
    )
    b = AppUser(
        username=_unique_username("lockB"),
        password_hash=hash_password("pw"),
        display_name="B",
        role=UserRole.admin,
        is_active=True,
    )
    db_session.add_all([a, b])
    db_session.commit()

    db1 = SessionLocal()
    locked_in_db1 = threading.Event()
    release_db1 = threading.Event()

    def hold_lock() -> None:
        _locked_active_admin_ids(db1)
        locked_in_db1.set()
        release_db1.wait(timeout=5)
        db1.rollback()
        db1.close()

    t1 = threading.Thread(target=hold_lock)
    t1.start()
    assert locked_in_db1.wait(timeout=2), "first transaction never acquired its lock"

    thread2_result: dict[str, float] = {}

    def attempt_lock() -> None:
        with SessionLocal() as db2:
            start = time.monotonic()
            _locked_active_admin_ids(db2)
            thread2_result["elapsed"] = time.monotonic() - start
            db2.rollback()

    t2 = threading.Thread(target=attempt_lock)
    t2.start()
    time.sleep(0.3)
    assert t2.is_alive(), "second transaction should still be blocked on the lock"

    release_db1.set()
    t1.join(timeout=5)
    t2.join(timeout=5)
    assert not t2.is_alive()
    assert thread2_result["elapsed"] >= 0.25, "second transaction returned before the lock was released"
