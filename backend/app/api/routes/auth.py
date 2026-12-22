from __future__ import annotations

from datetime import datetime, timedelta, timezone

import jwt
from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import ACCESS_COOKIE_NAME, REFRESH_COOKIE_NAME, get_current_user
from app.core.config import get_settings
from app.core.constants import LOGIN_LOCKOUT_MINUTES, MAX_FAILED_LOGIN_ATTEMPTS
from app.core.security import (
    DUMMY_PASSWORD_HASH,
    create_access_token,
    decode_access_token,
    hash_refresh_token,
    new_refresh_token,
    verify_password,
)
from app.db.session import get_db
from app.models.app_refresh_token import AppRefreshToken
from app.models.app_user import AppUser
from app.schemas.auth import CurrentUser, LoginRequest

router = APIRouter(prefix="/api/auth", tags=["auth"])


def _aware(value: datetime) -> datetime:
    """DATETIME columns come back naive (no tzinfo) via PyMySQL; this module
    treats them as UTC, the same convention refresh() below applies inline to
    AppRefreshToken.expires_at.
    """
    return value if value.tzinfo is not None else value.replace(tzinfo=timezone.utc)


def _is_locked_out(user: AppUser, now: datetime) -> bool:
    return user.locked_until is not None and _aware(user.locked_until) > now


def _settings():
    return get_settings()


def _set_auth_cookies(response: Response, *, access_token: str, refresh_token: str) -> None:
    settings = _settings()
    response.set_cookie(
        ACCESS_COOKIE_NAME,
        access_token,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
        domain=settings.cookie_domain,
        max_age=settings.access_token_expire_minutes * 60,
        path="/",
    )
    response.set_cookie(
        REFRESH_COOKIE_NAME,
        refresh_token,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
        domain=settings.cookie_domain,
        max_age=settings.refresh_token_expire_days * 24 * 3600,
        path="/api/auth",  # only ever sent back to the auth endpoints
    )


def _clear_auth_cookies(response: Response) -> None:
    settings = _settings()
    response.delete_cookie(ACCESS_COOKIE_NAME, path="/", domain=settings.cookie_domain)
    response.delete_cookie(REFRESH_COOKIE_NAME, path="/api/auth", domain=settings.cookie_domain)


@router.post("/login", response_model=CurrentUser)
def login(body: LoginRequest, response: Response, db: Session = Depends(get_db)) -> AppUser:
    user = db.scalar(select(AppUser).where(AppUser.username == body.username))
    if user is not None:
        # Serialise concurrent attempts on the same account. Without this, a
        # burst of parallel requests would all read the same
        # failed_login_attempts (and all see "not locked") before any of
        # them committed an increment -- N password guesses for the price of
        # one counted failure. Taking the row lock *before* looking at the
        # counter makes each attempt see the previous one's result (same
        # idea as services/admin_users.py _locked_active_admin_ids). Only
        # for accounts that exist: FOR UPDATE on a username that isn't there
        # would take a gap lock on the index instead.
        db.refresh(user, with_for_update=True)
    now = datetime.now(timezone.utc)

    # One slow password-hash verification on *every* path -- against the
    # account's real hash if it exists, a throwaway one if not -- so that how
    # long the answer takes doesn't reveal whether the username exists, is
    # inactive or is locked out (an unknown user used to answer in ~7 ms, a
    # real one in ~50). The verdict is only looked at further down, after the
    # lockout check: a locked account is refused even with the right password,
    # and an unknown user is refused whatever the throwaway hash says.
    password_ok = verify_password(
        body.password, user.password_hash if user is not None else DUMMY_PASSWORD_HASH
    )

    # Same message in every rejection branch below, so the response text
    # can't be used to tell wrong password / locked out / unknown username
    # apart either. (What is left of a timing difference is a database round
    # trip or two: an existing account also takes the row lock and, on a
    # failure, writes its counter.)
    invalid_credentials = HTTPException(status.HTTP_401_UNAUTHORIZED, "帳號或密碼錯誤")

    if user is not None and user.locked_until is not None:
        if _is_locked_out(user, now):
            raise invalid_credentials
        # Lockout window elapsed on its own: start a fresh attempt count
        # rather than leaving a stale lock/counter around forever.
        user.failed_login_attempts = 0
        user.locked_until = None

    if user is None or not user.is_active or not password_ok:
        if user is not None and user.is_active:
            user.failed_login_attempts += 1
            if user.failed_login_attempts >= MAX_FAILED_LOGIN_ATTEMPTS:
                user.locked_until = now + timedelta(minutes=LOGIN_LOCKOUT_MINUTES)
            db.commit()
        raise invalid_credentials

    user.failed_login_attempts = 0
    user.locked_until = None
    access_token = create_access_token(
        user_id=user.id, role=user.role.value, session_version=user.session_version
    )
    raw_refresh, refresh_hash, expires_at = new_refresh_token()
    db.add(AppRefreshToken(user_id=user.id, token_hash=refresh_hash, expires_at=expires_at))
    user.last_login_at = now
    db.commit()

    _set_auth_cookies(response, access_token=access_token, refresh_token=raw_refresh)
    return user


@router.post("/refresh", response_model=CurrentUser)
def refresh(request: Request, response: Response, db: Session = Depends(get_db)) -> AppUser:
    raw_refresh = request.cookies.get(REFRESH_COOKIE_NAME)
    if not raw_refresh:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "請重新登入")

    token_hash = hash_refresh_token(raw_refresh)
    token_row = db.scalar(select(AppRefreshToken).where(AppRefreshToken.token_hash == token_hash))
    now = datetime.now(timezone.utc)
    if (
        token_row is None
        or token_row.revoked_at is not None
        or token_row.expires_at.replace(tzinfo=timezone.utc) < now
    ):
        _clear_auth_cookies(response)
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "請重新登入")

    user = db.get(AppUser, token_row.user_id)
    if user is None or not user.is_active:
        _clear_auth_cookies(response)
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "帳號不存在或已停用")

    # Rotate: revoke the used refresh token and issue a new one, so a copied-out
    # cookie stops working the next time the legitimate browser refreshes.
    token_row.revoked_at = now
    access_token = create_access_token(
        user_id=user.id, role=user.role.value, session_version=user.session_version
    )
    raw_new_refresh, new_hash, new_expires = new_refresh_token()
    db.add(AppRefreshToken(user_id=user.id, token_hash=new_hash, expires_at=new_expires))
    db.commit()

    _set_auth_cookies(response, access_token=access_token, refresh_token=raw_new_refresh)
    return user


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(request: Request, response: Response, db: Session = Depends(get_db)) -> None:
    now = datetime.now(timezone.utc)
    raw_refresh = request.cookies.get(REFRESH_COOKIE_NAME)
    user_id: int | None = None

    if raw_refresh:
        token_hash = hash_refresh_token(raw_refresh)
        token_row = db.scalar(select(AppRefreshToken).where(AppRefreshToken.token_hash == token_hash))
        if token_row is not None and token_row.revoked_at is None:
            token_row.revoked_at = now
            user_id = token_row.user_id

    # Best-effort: also identify the user from the access-token cookie, so
    # logout still invalidates that user's live access tokens (see below)
    # even if the refresh cookie is already missing, expired or revoked.
    if user_id is None:
        raw_access = request.cookies.get(ACCESS_COOKIE_NAME)
        if raw_access:
            try:
                user_id = int(decode_access_token(raw_access)["sub"])
            except jwt.InvalidTokenError:
                pass

    if user_id is not None:
        user = db.get(AppUser, user_id)
        # Make every access token this user currently holds (this browser's
        # and any other open session's) stale right now, instead of leaving
        # them usable until their own ~20 minute expiry -- see
        # app/api/deps.py get_current_user's session_version check.
        # Another tab/device with its own still-valid refresh cookie just
        # transparently gets a fresh access token on its next request
        # (frontend/src/api/client.ts's 401 interceptor); it isn't logged
        # out by this. SQL expression rather than `+= 1` so concurrent
        # bumps can't lose an increment.
        if user is not None:
            user.session_version = AppUser.session_version + 1

    db.commit()
    _clear_auth_cookies(response)


@router.get("/me", response_model=CurrentUser)
def me(user: AppUser = Depends(get_current_user)) -> AppUser:
    return user
