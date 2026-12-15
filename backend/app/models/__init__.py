"""Import every ORM model here so that both Base.metadata (app_ tables) and
LegacyBase.metadata (existing param_store tables) are fully populated as
soon as `app.models` is imported anywhere -- alembic/env.py relies on this.
"""
from app.models.app_refresh_token import AppRefreshToken
from app.models.app_user import AppUser, UserRole
from app.models.legacy import ChangeLog

__all__ = ["AppUser", "UserRole", "AppRefreshToken", "ChangeLog"]
