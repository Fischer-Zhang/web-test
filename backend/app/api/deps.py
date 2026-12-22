from __future__ import annotations

import jwt
from fastapi import Cookie, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.security import decode_access_token
from app.db.session import get_db
from app.models.app_user import AppUser, UserRole

ACCESS_COOKIE_NAME = "access_token"
REFRESH_COOKIE_NAME = "refresh_token"


def get_current_user(
    access_token: str | None = Cookie(default=None, alias=ACCESS_COOKIE_NAME),
    db: Session = Depends(get_db),
) -> AppUser:
    if not access_token:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "未登入")
    try:
        payload = decode_access_token(access_token)
    except jwt.ExpiredSignatureError:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "登入已過期，請重新整理") from None
    except jwt.InvalidTokenError:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "無效的登入憑證") from None

    user = db.get(AppUser, int(payload["sub"]))
    if user is None or not user.is_active:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "帳號不存在或已停用")

    # Signature and expiry are fine, but the token may still have been
    # revoked since it was issued: logout and the admin "強制登出" action
    # (app/services/admin_users.py revoke_sessions) bump the user's
    # session_version, so a token carrying an older value stops working
    # immediately instead of merely until its own ~20 minute expiry catches
    # up. Tokens issued before this claim existed have no `sv`; treating
    # that as 0 (the column's starting value) keeps them valid until they
    # expire naturally, so deploying this logs nobody out.
    if payload.get("sv", 0) != user.session_version:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "登入已過期，請重新整理")

    return user


def require_role(*allowed: UserRole):
    """Dependency factory: `Depends(require_role(UserRole.admin))` etc.
    Used from Phase 7 onwards for admin-only routes (user management).
    """

    def _checker(user: AppUser = Depends(get_current_user)) -> AppUser:
        if user.role not in allowed:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "沒有權限執行此操作")
        return user

    return _checker
