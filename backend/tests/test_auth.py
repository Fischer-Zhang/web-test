from __future__ import annotations

import threading
from datetime import datetime, timedelta, timezone

import jwt
from argon2 import extract_parameters
from fastapi.testclient import TestClient

import app.api.routes.auth as auth_routes
from app.core.config import get_settings
from app.core.constants import LOGIN_LOCKOUT_MINUTES, MAX_FAILED_LOGIN_ATTEMPTS
from app.core.security import DUMMY_PASSWORD_HASH, hash_password
from app.main import app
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


# ---------------------------------------------------------------------------
# Login throttling: MAX_FAILED_LOGIN_ATTEMPTS consecutive wrong passwords lock
# the account for LOGIN_LOCKOUT_MINUTES.
# ---------------------------------------------------------------------------


def _login(client, username, password):
    return client.post(
        "/api/auth/login", json={"username": username, "password": password}, headers=CSRF_HEADERS
    )


def _reload(db_session, user: AppUser) -> AppUser:
    """Re-read the user as the *other* connections (the API's own sessions)
    left it. rollback() first, not just expire_all(): this session already
    has an open REPEATABLE READ transaction (e.g. from _make_user's
    refresh()), whose snapshot would otherwise keep serving the old row."""
    user_id = user.id
    db_session.rollback()
    return db_session.get(AppUser, user_id)


def _fail_login(client, username, times):
    for _ in range(times):
        assert _login(client, username, "wrong-password").status_code == 401


def test_account_locks_after_max_failed_attempts(client, db_session):
    user = _make_user(db_session, username="heidi", password="correct-horse")
    _fail_login(client, "heidi", MAX_FAILED_LOGIN_ATTEMPTS)

    # The right password no longer works while locked -- that is the whole point.
    assert _login(client, "heidi", "correct-horse").status_code == 401

    user = _reload(db_session, user)
    assert user.failed_login_attempts == MAX_FAILED_LOGIN_ATTEMPTS
    assert user.locked_until is not None
    remaining = user.locked_until.replace(tzinfo=timezone.utc) - datetime.now(timezone.utc)
    # +1s on the upper bound: a MySQL DATETIME rounds to whole seconds, which
    # can land up to half a second *after* the exact lock time.
    assert timedelta(minutes=LOGIN_LOCKOUT_MINUTES - 1) < remaining <= timedelta(
        minutes=LOGIN_LOCKOUT_MINUTES, seconds=1
    )


def test_one_attempt_short_of_the_limit_does_not_lock(client, db_session):
    user = _make_user(db_session, username="ivan", password="correct-horse")
    _fail_login(client, "ivan", MAX_FAILED_LOGIN_ATTEMPTS - 1)

    assert _login(client, "ivan", "correct-horse").status_code == 200
    assert _reload(db_session, user).locked_until is None


def test_successful_login_resets_the_failure_count(client, db_session):
    user = _make_user(db_session, username="judy", password="correct-horse")
    _fail_login(client, "judy", MAX_FAILED_LOGIN_ATTEMPTS - 1)
    assert _login(client, "judy", "correct-horse").status_code == 200
    assert _reload(db_session, user).failed_login_attempts == 0

    # Without the reset this would be failures 5..8 and lock the account.
    _fail_login(client, "judy", MAX_FAILED_LOGIN_ATTEMPTS - 1)
    assert _login(client, "judy", "correct-horse").status_code == 200


def test_lockout_expires_and_the_count_starts_over(client, db_session):
    user = _make_user(db_session, username="karl", password="correct-horse")
    _fail_login(client, "karl", MAX_FAILED_LOGIN_ATTEMPTS)
    assert _login(client, "karl", "correct-horse").status_code == 401

    # Time travel: pretend the lockout window ended a minute ago.
    user = _reload(db_session, user)
    user.locked_until = datetime.now(timezone.utc) - timedelta(minutes=1)
    db_session.commit()

    # A wrong attempt after expiry counts as failure #1, not as #6 -- the old
    # tally must not carry over and instantly re-lock the account...
    _fail_login(client, "karl", 1)
    user = _reload(db_session, user)
    assert user.failed_login_attempts == 1
    assert user.locked_until is None

    # ...and the right password works again.
    assert _login(client, "karl", "correct-horse").status_code == 200


def test_rejection_message_is_identical_for_wrong_password_locked_and_unknown_user(client, db_session):
    _make_user(db_session, username="laura", password="correct-horse")
    unknown = _login(client, "no-such-user", "whatever")
    wrong = _login(client, "laura", "wrong-password")
    _fail_login(client, "laura", MAX_FAILED_LOGIN_ATTEMPTS - 1)  # now locked
    locked = _login(client, "laura", "correct-horse")

    assert unknown.status_code == wrong.status_code == locked.status_code == 401
    assert unknown.json() == wrong.json() == locked.json()


def test_failures_on_unknown_or_inactive_accounts_are_not_tracked(client, db_session):
    inactive = _make_user(db_session, username="mallory", password="correct-horse")
    inactive.is_active = False
    db_session.commit()

    _fail_login(client, "no-such-user", MAX_FAILED_LOGIN_ATTEMPTS + 2)
    _fail_login(client, "mallory", MAX_FAILED_LOGIN_ATTEMPTS + 2)

    inactive = _reload(db_session, inactive)
    assert inactive.failed_login_attempts == 0
    assert inactive.locked_until is None


def test_every_rejection_path_pays_for_exactly_one_password_verification(client, db_session, monkeypatch):
    """How long a failed login takes must not reveal whether the username
    exists, is inactive or is locked out. "No such user" used to skip the slow
    Argon2 verification (7 ms against 51 ms), which made usernames
    enumerable by timing alone. Counting calls to verify_password instead of
    timing anything: deterministic, and it is the thing that costs the time.
    """
    verified_against: list[str] = []
    real_verify = auth_routes.verify_password

    def spy(raw_password: str, password_hash: str) -> bool:
        verified_against.append(password_hash)
        return real_verify(raw_password, password_hash)

    monkeypatch.setattr(auth_routes, "verify_password", spy)

    active = _make_user(db_session, username="tess", password="correct-horse")
    inactive = _make_user(db_session, username="ulrich", password="correct-horse")
    inactive.is_active = False
    locked = _make_user(db_session, username="vera", password="correct-horse")
    db_session.commit()
    _fail_login(client, "vera", MAX_FAILED_LOGIN_ATTEMPTS)  # now locked

    def hash_used_for(username: str, password: str) -> str:
        verified_against.clear()
        assert _login(client, username, password).status_code == 401
        assert len(verified_against) == 1, f"{username}: {len(verified_against)} verifications"
        return verified_against[0]

    assert hash_used_for("no-such-user", "whatever") == DUMMY_PASSWORD_HASH
    assert hash_used_for("tess", "wrong-password") == active.password_hash
    assert hash_used_for("ulrich", "correct-horse") == inactive.password_hash
    # Locked: refused even with the right password, and still pays for the check.
    assert hash_used_for("vera", "correct-horse") == locked.password_hash


def test_dummy_hash_costs_the_same_as_a_real_one_and_never_matches():
    """It only evens out the timing if it is as expensive to verify as a real
    hash, i.e. made with the same Argon2 parameters."""
    assert extract_parameters(DUMMY_PASSWORD_HASH) == extract_parameters(hash_password("anything"))
    for guess in ("", "dummy", "password", DUMMY_PASSWORD_HASH):
        assert not auth_routes.verify_password(guess, DUMMY_PASSWORD_HASH)


def test_parallel_guesses_cannot_outrun_the_lockout(db_session):
    """A burst of simultaneous wrong-password requests must still be counted
    one by one. Without a row lock they would all read the same
    failed_login_attempts (0) and all pass the "not locked" check before any
    of them committed an increment: N guesses for the price of one counted
    failure, so the lockout could be bypassed just by sending requests in
    parallel."""
    user = _make_user(db_session, username="nina", password="correct-horse")
    attempts = 3 * MAX_FAILED_LOGIN_ATTEMPTS
    barrier = threading.Barrier(attempts)
    statuses: list[int] = []

    def hammer() -> None:
        with TestClient(app) as c:
            barrier.wait(timeout=10)
            statuses.append(_login(c, "nina", "wrong-password").status_code)

    threads = [threading.Thread(target=hammer) for _ in range(attempts)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=60)
    assert not any(t.is_alive() for t in threads), "a login attempt hung"
    assert statuses == [401] * attempts

    user = _reload(db_session, user)
    # Exactly MAX attempts were allowed to run and be counted; everything
    # queued behind them found the account already locked and was turned
    # away without being counted (or checked) at all.
    assert user.failed_login_attempts == MAX_FAILED_LOGIN_ATTEMPTS
    assert user.locked_until is not None


# ---------------------------------------------------------------------------
# Access-token revocation: logout (and the admin 強制登出, see
# test_admin_users.py) must kill access tokens that were already handed out,
# not just stop new ones from being issued.
# ---------------------------------------------------------------------------


def _replayed(token: str) -> TestClient:
    """A brand-new client carrying only a copy of an access-token cookie --
    what someone who captured the cookie value would have."""
    thief = TestClient(app)
    thief.cookies.set("access_token", token)
    return thief


def test_logout_invalidates_the_access_token_itself(client, db_session):
    _make_user(db_session, username="oscar", password="correct-horse")
    token = _login(client, "oscar", "correct-horse").cookies.get("access_token")
    assert _replayed(token).get("/api/auth/me").status_code == 200

    assert client.post("/api/auth/logout", headers=CSRF_HEADERS).status_code == 204

    # Clearing the browser's cookie is not enough: a copy of the token must be dead too.
    assert _replayed(token).get("/api/auth/me").status_code == 401


def test_logout_still_invalidates_when_only_the_access_cookie_is_present(client, db_session):
    _make_user(db_session, username="peggy", password="correct-horse")
    token = _login(client, "peggy", "correct-horse").cookies.get("access_token")

    only_access = _replayed(token)  # no refresh cookie at all
    assert only_access.post("/api/auth/logout", headers=CSRF_HEADERS).status_code == 204

    assert _replayed(token).get("/api/auth/me").status_code == 401


def test_logout_does_not_end_the_users_other_sessions(db_session):
    """Logging out in one browser makes every access token stale (that is how
    the revocation works), but another browser with its own refresh cookie
    just transparently gets a fresh one -- it is not logged out."""
    _make_user(db_session, username="quinn", password="correct-horse")
    laptop, desktop = TestClient(app), TestClient(app)
    _login(laptop, "quinn", "correct-horse")
    _login(desktop, "quinn", "correct-horse")

    assert laptop.post("/api/auth/logout", headers=CSRF_HEADERS).status_code == 204

    assert desktop.get("/api/auth/me").status_code == 401  # its old access token is stale...
    assert desktop.post("/api/auth/refresh", headers=CSRF_HEADERS).status_code == 200  # ...but it can renew
    assert desktop.get("/api/auth/me").status_code == 200


def test_logging_back_in_right_after_logout_works(client, db_session):
    """A token issued immediately after a logout must be valid. (An earlier
    design compared the JWT's whole-second `iat` with a rounded DATETIME and
    rejected such tokens for a second or two.)"""
    _make_user(db_session, username="rupert", password="correct-horse")
    _login(client, "rupert", "correct-horse")
    client.post("/api/auth/logout", headers=CSRF_HEADERS)

    assert _login(client, "rupert", "correct-horse").status_code == 200
    assert client.get("/api/auth/me").status_code == 200


def test_token_issued_before_the_sv_claim_existed_stays_valid_until_revoked(client, db_session):
    """Deploying this must not log anyone out: a token minted by the previous
    version has no `sv` claim, which counts as 0 -- the column's starting value."""
    user = _make_user(db_session, username="sybil", password="correct-horse")
    settings = get_settings()
    now = datetime.now(timezone.utc)
    legacy_token = jwt.encode(
        {
            "sub": str(user.id),
            "role": user.role.value,
            "iat": now,
            "exp": now + timedelta(minutes=5),
            "type": "access",
        },
        settings.jwt_secret,
        algorithm=settings.jwt_algorithm,
    )
    assert _replayed(legacy_token).get("/api/auth/me").status_code == 200

    user.session_version += 1  # e.g. the user logged out somewhere
    db_session.commit()
    assert _replayed(legacy_token).get("/api/auth/me").status_code == 401
