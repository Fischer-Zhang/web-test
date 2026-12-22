from __future__ import annotations

import hashlib
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError

from app.core.config import get_settings

_hasher = PasswordHasher()


def hash_password(raw_password: str) -> str:
    return _hasher.hash(raw_password)


def verify_password(raw_password: str, password_hash: str) -> bool:
    try:
        return _hasher.verify(password_hash, raw_password)
    except VerifyMismatchError:
        return False
    except Exception:
        # Any other hasher error (corrupt/unknown hash format, ...) must not crash login.
        return False


def needs_rehash(password_hash: str) -> bool:
    return _hasher.check_needs_rehash(password_hash)


# Verified against (and the result thrown away) when a login names an account
# that doesn't exist, so that attempt costs the same slow Argon2 verification
# as one against a real account -- otherwise "no such user" answers in a few
# milliseconds and "wrong password" in ~50, which tells a caller which
# usernames exist. Made from a random password nobody knows, with the same
# PasswordHasher (hence the same cost parameters) as every real hash.
DUMMY_PASSWORD_HASH = _hasher.hash(secrets.token_urlsafe(32))


# --- Access token: short-lived JWT, carried in an httpOnly cookie ---


def create_access_token(*, user_id: int, role: str, session_version: int) -> str:
    """`session_version` (AppUser.session_version) goes in the `sv` claim;
    app/api/deps.py get_current_user() rejects the token as soon as the
    user's column value no longer matches it (logout / admin 強制登出).
    Required on purpose: a caller that forgot it would mint tokens that are
    silently stale for any user who has ever been logged out.
    """
    settings = get_settings()
    now = datetime.now(timezone.utc)
    payload: dict[str, Any] = {
        "sub": str(user_id),
        "role": role,
        "sv": session_version,
        "iat": now,
        "exp": now + timedelta(minutes=settings.access_token_expire_minutes),
        "type": "access",
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)


def decode_access_token(token: str) -> dict[str, Any]:
    settings = get_settings()
    payload = jwt.decode(token, settings.jwt_secret, algorithms=[settings.jwt_algorithm])
    if payload.get("type") != "access":
        raise jwt.InvalidTokenError("not an access token")
    return payload


# --- Refresh token: opaque random string; only its sha256 hash is stored in
#     app_refresh_tokens, so a leaked database dump never yields usable tokens. ---


def new_refresh_token() -> tuple[str, str, datetime]:
    """Return (raw_token_for_cookie, sha256_hash_for_db, expires_at)."""
    settings = get_settings()
    raw = secrets.token_urlsafe(48)
    token_hash = hashlib.sha256(raw.encode("utf-8")).hexdigest()
    expires_at = datetime.now(timezone.utc) + timedelta(days=settings.refresh_token_expire_days)
    return raw, token_hash, expires_at


def hash_refresh_token(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()
