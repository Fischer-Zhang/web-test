"""SQLAlchemy models for tables that already exist in param_store and are
owned by the existing Excel/VBA system (see db/business-rules.md and
db/schema_reference.sql for the full, confirmed structure).

These map against LegacyBase (app/db/legacy_base.py) -- a *different*
declarative base from app/db/base.py's Base. Alembic's target_metadata only
ever points at Base, so nothing in this file is ever touched by
`alembic upgrade` / `alembic revision --autogenerate`, on purpose: Excel
keeps writing to these same tables in parallel with this app.

Only add a model here once its real column list has been confirmed against
the database, not from guesswork. More tables (tolerance_*, console_*, the
generic preset_*/corner_radius/prop_items grids) land here in later phases
(see the plan's Phase 5-6).
"""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from sqlalchemy import DECIMAL, BigInteger, ForeignKey, SmallInteger, String, func
from sqlalchemy.dialects.mysql import DATETIME as MySQLDateTime
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.schema import Computed

from app.db.legacy_base import LegacyBase


class SteelGrade(LegacyBase):
    """鋼種主檔 (db/business-rules.md §8, db/schema_reference.sql).

    `version` drives this table's own optimistic-lock mode (distinct from
    the grid engine's old-value-match mode -- see business-rules.md §3):
    SQLAlchemy's version_id_col makes every UPDATE emitted for this class
    include `WHERE version = <value loaded into this object>` and raises
    StaleDataError if that matches zero rows, which app/services/
    steel_grades.py converts into the same 409 conflict shape the grid
    engine uses.
    """

    __tablename__ = "steel_grades"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    code: Mapped[str | None] = mapped_column(String(10), nullable=True)
    standard: Mapped[str] = mapped_column(String(32))
    category: Mapped[str] = mapped_column(String(32))
    subcategory: Mapped[str | None] = mapped_column(String(32), nullable=True)
    name: Mapped[str] = mapped_column(String(64))
    short_name: Mapped[str | None] = mapped_column(String(32), nullable=True)
    other_elements: Mapped[str | None] = mapped_column(String(100), nullable=True)
    characteristics: Mapped[str | None] = mapped_column(String(255), nullable=True)
    remarks: Mapped[str | None] = mapped_column(String(500), nullable=True)
    status: Mapped[str] = mapped_column(String(16), default="使用中")
    created_by: Mapped[str] = mapped_column(String(32), default="")
    updated_by: Mapped[str] = mapped_column(String(32), default="")
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())
    version: Mapped[int] = mapped_column(default=1)

    __mapper_args__ = {"version_id_col": version}

    compositions: Mapped[list[SteelComposition]] = relationship(
        back_populates="grade",
        cascade="all, delete-orphan",
        order_by="SteelComposition.element",
    )
    annealing: Mapped[SteelAnnealing | None] = relationship(
        back_populates="grade", cascade="all, delete-orphan", uselist=False
    )


class SteelComposition(LegacyBase):
    """化學成分，複合主鍵 (grade_id, element)，無獨立 id。"""

    __tablename__ = "steel_compositions"

    grade_id: Mapped[int] = mapped_column(ForeignKey("steel_grades.id"), primary_key=True)
    element: Mapped[str] = mapped_column(String(2), primary_key=True)
    min_pct: Mapped[Decimal | None] = mapped_column(DECIMAL(7, 4), nullable=True)
    max_pct: Mapped[Decimal | None] = mapped_column(DECIMAL(7, 4), nullable=True)
    raw_text: Mapped[str | None] = mapped_column(String(32), nullable=True)

    grade: Mapped[SteelGrade] = relationship(back_populates="compositions")


class SteelAnnealing(LegacyBase):
    """標準退火條件，1:1 (UNIQUE grade_id)。heat_hours/cool_hours/hrb_center
    是 MySQL STORED GENERATED 欄位 (db/business-rules.md §6) -- mapped_column's
    Computed() tells SQLAlchemy never to put these in an INSERT/UPDATE
    (confirmed: the compiled INSERT omits them entirely), which is the only
    thing that matters here since this table is never created via this ORM
    (LegacyBase is outside Alembic's target_metadata, see legacy_base.py).
    """

    __tablename__ = "steel_annealing"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    grade_id: Mapped[int] = mapped_column(ForeignKey("steel_grades.id"), unique=True)
    ac1_temp: Mapped[int | None] = mapped_column(SmallInteger, nullable=True)
    anneal_type: Mapped[str | None] = mapped_column(String(64), nullable=True)
    hold_temp: Mapped[int] = mapped_column(SmallInteger)
    hold_hours: Mapped[Decimal | None] = mapped_column(DECIMAL(4, 1), nullable=True)
    heat_rate: Mapped[int] = mapped_column(SmallInteger)
    heat_hours: Mapped[Decimal | None] = mapped_column(
        DECIMAL(5, 1), Computed("ROUND((hold_temp - 550) / NULLIF(heat_rate, 0), 1)"), nullable=True
    )
    cool_rate: Mapped[int] = mapped_column(SmallInteger)
    cool_to_temp: Mapped[int] = mapped_column(SmallInteger)
    cool_hours: Mapped[Decimal | None] = mapped_column(
        DECIMAL(5, 1), Computed("ROUND((hold_temp - cool_to_temp) / NULLIF(cool_rate, 0), 1)"), nullable=True
    )
    hrb_min: Mapped[Decimal | None] = mapped_column(DECIMAL(4, 1), nullable=True)
    hrb_max: Mapped[Decimal | None] = mapped_column(DECIMAL(4, 1), nullable=True)
    hrb_center: Mapped[Decimal | None] = mapped_column(
        DECIMAL(4, 0), Computed("ROUND((hrb_min + hrb_max) / 2, 0)"), nullable=True
    )

    grade: Mapped[SteelGrade] = relationship(back_populates="annealing")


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
