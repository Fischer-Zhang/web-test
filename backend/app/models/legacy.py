"""SQLAlchemy models for tables that already exist in param_store and are
owned by the existing Excel/VBA system (see db/business-rules.md and
db/schema_reference.sql for the full, confirmed structure).

These map against LegacyBase (app/db/legacy_base.py) -- a *different*
declarative base from app/db/base.py's Base. Alembic's target_metadata only
ever points at Base, so nothing in this file is ever touched by
`alembic upgrade` / `alembic revision --autogenerate`, on purpose: Excel
keeps writing to these same tables in parallel with this app.

Only add a model here once its real column list has been confirmed against
the database, not from guesswork. More tables (steel_grades, tolerance_*,
console_*, the generic preset_*/corner_radius/prop_items grids) land here in
later phases (see the plan's Phase 2-6); this file starts with just
ChangeLog, which every later phase needs for write_log().
"""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import BigInteger, String, func
from sqlalchemy.dialects.mysql import DATETIME as MySQLDateTime
from sqlalchemy.orm import Mapped, mapped_column

from app.db.legacy_base import LegacyBase


class ChangeLog(LegacyBase):
    """Shared modification history, written by both Excel (VBA
    ConsoleCore.WriteLog) and this app (app.services.change_log.write_log).
    `changed_by` should be the acting user's display name, not their login
    username, to match the "真實姓名 (帳號)" style Excel already writes.
    """

    __tablename__ = "change_log"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    action_type: Mapped[str] = mapped_column(String(10))
    db_name: Mapped[str | None] = mapped_column(String(64), nullable=True)
    table_name: Mapped[str] = mapped_column(String(64))
    record_key: Mapped[str] = mapped_column(String(255))
    changed_by: Mapped[str] = mapped_column(String(50))
    change_note: Mapped[str | None] = mapped_column(String(500), nullable=True)
    # DATETIME(6): MySQL dialect type with fsp=6 (microsecond precision), matching
    # the real column. Plain sqlalchemy.DateTime(6) would be wrong here -- its
    # first positional arg is the unrelated `timezone: bool` flag, not precision.
    changed_at: Mapped[datetime] = mapped_column(MySQLDateTime(fsp=6), server_default=func.now())
