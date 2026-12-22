from __future__ import annotations

import enum
from datetime import datetime

from sqlalchemy import DateTime, Enum, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class UserRole(str, enum.Enum):
    viewer = "viewer"
    editor = "editor"
    admin = "admin"


class AppUser(Base):
    """A web-app login account. Distinct from the Windows/Office identity the
    Excel macro console uses (ConsoleCore.CurrentUser) -- see
    db/business-rules.md for how `change_log.changed_by` stays comparable
    between the two systems during the parallel-run period.
    """

    __tablename__ = "app_users"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    username: Mapped[str] = mapped_column(String(50), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    display_name: Mapped[str] = mapped_column(String(50))
    role: Mapped[UserRole] = mapped_column(Enum(UserRole), default=UserRole.viewer)
    is_active: Mapped[bool] = mapped_column(default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), onupdate=func.now())
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    # --- Login throttling (app/api/routes/auth.py login()) ---
    failed_login_attempts: Mapped[int] = mapped_column(default=0, server_default="0")
    locked_until: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    # --- Access-token revocation (app/api/deps.py get_current_user()) ---
    # Every access token carries the value this column had when it was
    # issued (the `sv` claim) and is only accepted while it still equals the
    # current value. Bumped on self-logout and on the admin "強制登出"
    # action (app/services/admin_users.py revoke_sessions), so both take
    # effect immediately instead of only once the stateless JWT's own ~20
    # minute expiry catches up. A counter rather than a timestamp on
    # purpose: a JWT's `iat` is whole seconds while a MySQL DATETIME rounds,
    # so comparing the two would wrongly reject a token issued right after a
    # bump (e.g. logging back in within a second or two of logging out).
    session_version: Mapped[int] = mapped_column(default=0, server_default="0")
