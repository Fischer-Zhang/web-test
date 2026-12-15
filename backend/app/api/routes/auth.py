from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import ACCESS_COOKIE_NAME, REFRESH_COOKIE_NAME, get_current_user
from app.core.config import get_settings
from app.core.security import (
    create_access_token,
    hash_refresh_token,
    new_refresh_token,
    verify_password,
)
from app.db.session import get_db
from app.models.app_refresh_token import AppRefreshToken
from app.models.app_user import AppUser
from app.schemas.auth import CurrentUser, LoginRequest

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


@router.post("/login", response_model=CurrentUser)
def login(body: LoginRequest, response: Response, db: Session = Depends(get_db)) -> AppUser:
    user = db.scalar(select(AppUser).where(AppUser.username == body.username))
    if user is None or not user.is_active or not verify_password(body.password, user.password_hash):
        # Same message whichever part is wrong, so the error can't be used to
        # enumerate valid usernames.
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "帳號或密碼錯誤")

    access_token = create_access_token(user_id=user.id, role=user.role.value)
    raw_refresh, refresh_hash, expires_at = new_refresh_token()
    db.add(AppRefreshToken(user_id=user.id, token_hash=refresh_hash, expires_at=expires_at))
    user.last_login_at = datetime.now(timezone.utc)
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
    access_token = create_access_token(user_id=user.id, role=user.role.value)
    raw_new_refresh, new_hash, new_expires = new_refresh_token()
    db.add(AppRefreshToken(user_id=user.id, token_hash=new_hash, expires_at=new_expires))
    db.commit()

    _set_auth_cookies(response, access_token=access_token, refresh_token=raw_new_refresh)
    return user


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(request: Request, response: Response, db: Session = Depends(get_db)) -> None:
    raw_refresh = request.cookies.get(REFRESH_COOKIE_NAME)
    if raw_refresh:
        token_hash = hash_refresh_token(raw_refresh)
        token_row = db.scalar(select(AppRefreshToken).where(AppRefreshToken.token_hash == token_hash))
        if token_row is not None and token_row.revoked_at is None:
            token_row.revoked_at = datetime.now(timezone.utc)
            db.commit()
    _clear_auth_cookies(response)


@router.get("/me", response_model=CurrentUser)
def me(user: AppUser = Depends(get_current_user)) -> AppUser:
    return user
