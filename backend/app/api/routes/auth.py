from __future__ import annotations

from datetime import datetime, timezone

import jwt
from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import ACCESS_COOKIE_NAME, REFRESH_COOKIE_NAME, get_current_user
from app.core.config import get_settings
from app.core.constants import LOGIN_LOCKOUT_MINUTES, MIN_PASSWORD_LENGTH
from app.core.security import (
    DUMMY_PASSWORD_HASH,
    create_access_token,
    decode_access_token,
    hash_password,
    hash_refresh_token,
    new_refresh_token,
    verify_password,
)
from app.db.session import get_db
from app.models.app_refresh_token import AppRefreshToken
from app.models.app_user import AppUser
from app.schemas.auth import ChangePasswordRequest, CurrentUser, LoginRequest
from app.services.admin_users import revoke_sessions
from app.services.login_guard import count_attempt, is_locked_out

router = APIRouter(prefix="/api/auth", tags=["auth"])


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


def _start_session(db: Session, response: Response, user: AppUser) -> None:
    """Commits, then hands the browser its two cookies."""
    access_token = create_access_token(
        user_id=user.id, role=user.role.value, session_version=user.session_version
    )
    raw_refresh, refresh_hash, expires_at = new_refresh_token()
    db.add(AppRefreshToken(user_id=user.id, token_hash=refresh_hash, expires_at=expires_at))
    db.commit()
    _set_auth_cookies(response, access_token=access_token, refresh_token=raw_refresh)


@router.post("/login", response_model=CurrentUser)
def login(body: LoginRequest, response: Response, db: Session = Depends(get_db)) -> AppUser:
    user = db.scalar(select(AppUser).where(AppUser.username == body.username))
    if user is not None:
        # Taken before the failure counter is read: see count_attempt(). Only
        # for accounts that exist: FOR UPDATE on a username that isn't there
        # would take a gap lock on the index instead.
        db.refresh(user, with_for_update=True)
    now = datetime.now(timezone.utc)

    # One slow password-hash verification on *every* path -- against the
    # account's real hash if it exists, a throwaway one if not -- so that how
    # long the answer takes doesn't reveal whether the username exists, is
    # inactive or is locked out (an unknown user used to answer in ~7 ms, a
    # real one in ~50).
    password_ok = verify_password(
        body.password, user.password_hash if user is not None else DUMMY_PASSWORD_HASH
    )

    if user is None or not user.is_active or not count_attempt(user, password_ok=password_ok, now=now):
        db.commit()
        # The same message whether the password was wrong, the account is
        # locked or inactive, or there is no such user, so that it can't be
        # used to tell them apart either. (What is left of a timing difference
        # is a database round trip or two.)
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "帳號或密碼錯誤")

    # On the database's clock, like every other time the pages show.
    user.last_login_at = func.now()
    _start_session(db, response, user)
    return user


@router.post("/change-password", response_model=CurrentUser)
def change_password(
    body: ChangePasswordRequest,
    response: Response,
    db: Session = Depends(get_db),
    user: AppUser = Depends(get_current_user),
) -> AppUser:
    """Everything that can go wrong here is a 422, a wrong current password
    included: a 401 means "session over" to the page, which would renew the
    session and send the request again -- counting the mistake twice."""
    if len(body.new_password) < MIN_PASSWORD_LENGTH:
        raise _refused(f"新密碼至少要 {MIN_PASSWORD_LENGTH} 個字")
    if body.new_password == body.current_password:
        raise _refused("新密碼不可以和目前的密碼相同")

    db.refresh(user, with_for_update=True)
    now = datetime.now(timezone.utc)
    current_ok = verify_password(body.current_password, user.password_hash)
    if not count_attempt(user, password_ok=current_ok, now=now):
        locked = is_locked_out(user, now)
        db.commit()
        # Unlike at the login page, there is nothing to hide from someone who
        # is logged in to this very account.
        raise _refused(
            f"輸錯太多次，這個帳號暫時鎖定，請 {LOGIN_LOCKOUT_MINUTES} 分鐘後再試"
            if locked
            else "目前的密碼不正確"
        )

    user.password_hash = hash_password(body.new_password)
    # Whoever else is logged in to this account has to know the new password
    # from here on; this browser gets a new session.
    revoke_sessions(db, user)
    db.flush()
    _start_session(db, response, user)
    return user


def _refused(message: str) -> HTTPException:
    return HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, {"errors": [f"‧{message}"]})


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
