from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class AppRefreshToken(Base):
    """One row per issued refresh token. Only a sha256 hash of the actual
    token is stored, so a stolen database dump can't be replayed as cookies.
    `revoked_at` lets an admin force a user's sessions to end (plan: 使用者
    管理頁 in Phase 7), and login rotates the token on every /auth/refresh
    call so an old cookie copy stops working the moment it's used once.
    """

    __tablename__ = "app_refresh_tokens"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("app_users.id", ondelete="CASCADE"), index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)  # sha256 hex digest
    expires_at: Mapped[datetime] = mapped_column(DateTime)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
