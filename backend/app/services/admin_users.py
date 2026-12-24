"""Admin user management (Phase 7). app_users has no hard-delete path, same
as every other table this app manages (steel_grades/the generic grids all
use an is_active-style flag instead) -- deactivating is how an account is
retired, which also keeps change_log's changed_by history meaningful.
"""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.models.app_refresh_token import AppRefreshToken
from app.models.app_user import AppUser, UserRole
from app.schemas.admin_user import AdminUserCreateRequest, AdminUserUpdateRequest
from app.services.login_guard import forget_attempts


class AdminUserValidationError(Exception):
    def __init__(self, errors: list[str]) -> None:
        super().__init__("; ".join(errors))
        self.errors = errors


class AdminUserConflictError(Exception):
    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class AdminUserNotFoundError(Exception):
    pass


def list_users(db: Session) -> list[AppUser]:
    return list(db.scalars(select(AppUser).order_by(AppUser.username)).all())


def create_user(db: Session, payload: AdminUserCreateRequest) -> AppUser:
    username = payload.username.strip()
    display_name = payload.display_name.strip()
    if not username or not display_name:
        raise AdminUserValidationError(["‧帳號、顯示名稱不可空白（或只有空白字元）"])

    user = AppUser(
        username=username,
        password_hash=hash_password(payload.password),
        display_name=display_name,
        role=payload.role,
        is_active=True,
    )
    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise AdminUserConflictError(f"帳號「{username}」已存在") from None
    db.refresh(user)
    return user


def _locked_active_admin_ids(db: Session) -> set[int]:
    """Row-locks every currently active admin for the rest of the caller's
    transaction and returns their ids.

    Deliberately does NOT take an "excluding this id" parameter: an earlier
    version did, via a WHERE id != :target clause, but that made two
    concurrent requests -- each deactivating a *different* one of exactly
    two active admins -- lock disjoint rows (request A's query excludes B
    and only locks B... excludes A and only locks A for request B), so
    neither blocked the other and both could pass, leaving zero. Locking
    the *same* unfiltered set every time means the second request's lock
    acquisition genuinely blocks until the first commits, at which point
    FOR UPDATE's current-read semantics (not a stale snapshot) correctly
    sees the first request's change already applied.
    """
    stmt = (
        select(AppUser.id)
        .where(AppUser.role == UserRole.admin, AppUser.is_active.is_(True))
        .with_for_update()
    )
    return set(db.scalars(stmt))


def revoke_sessions(db: Session, user: AppUser) -> None:
    now = datetime.now(timezone.utc)
    db.execute(
        update(AppRefreshToken)
        .where(AppRefreshToken.user_id == user.id, AppRefreshToken.revoked_at.is_(None))
        .values(revoked_at=now)
    )
    # Revoking the refresh tokens alone only stops this user from getting a
    # *new* access token later; any access token already handed out would
    # otherwise keep working, unrevoked, until its own ~20 minute expiry --
    # defeating the point of an admin "強制登出" action meant to take effect
    # right away. Bumping session_version makes every one of them stale at
    # once (see app/api/deps.py get_current_user's matching check). Done as
    # a SQL expression, not `+= 1` in Python, so two concurrent bumps can't
    # both read the same old value and lose one increment.
    user.session_version = AppUser.session_version + 1


def update_user(
    db: Session, user_id: int, payload: AdminUserUpdateRequest, *, acting_user_id: int
) -> AppUser:
    user = db.get(AppUser, user_id)
    if user is None:
        raise AdminUserNotFoundError()

    is_self = user_id == acting_user_id
    demoting = payload.role is not None and payload.role != UserRole.admin and user.role == UserRole.admin
    deactivating = payload.is_active is False and user.is_active

    display_name = payload.display_name.strip() if payload.display_name is not None else None

    errors: list[str] = []
    if payload.display_name is not None and not display_name:
        errors.append("‧顯示名稱不可空白（或只有空白字元）")
    if is_self and (payload.role is not None or payload.is_active is not None):
        errors.append("‧不能修改自己的角色或啟用狀態，請另一位管理員操作")
    if (demoting or deactivating) and user.role == UserRole.admin:
        # See _locked_active_admin_ids' docstring: must stay inside the same
        # transaction as the commit below for the lock to actually
        # serialize against a concurrent request targeting a different admin.
        active_admin_ids = _locked_active_admin_ids(db)
        if active_admin_ids - {user.id} == set():
            errors.append("‧這是目前唯一的啟用中管理員帳號，不能停用或降級，請先設定另一位管理員")
    if errors:
        raise AdminUserValidationError(errors)

    if display_name is not None:
        user.display_name = display_name
    if payload.role is not None:
        user.role = payload.role
    if payload.password is not None:
        user.password_hash = hash_password(payload.password)
        # Often enough the reason for the reset is a lockout.
        forget_attempts(user)
    if payload.is_active is not None:
        user.is_active = payload.is_active
    # A new password is of little use against whoever is already in. (Not for
    # one's own: that would end the session this request came from.)
    if payload.is_active is False or (payload.password is not None and not is_self):
        revoke_sessions(db, user)

    db.commit()
    db.refresh(user)
    return user
