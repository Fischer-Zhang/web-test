from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, timedelta

from sqlalchemy import ColumnElement, func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.features.param_console.models import ChangeLog
from app.features.param_console.schemas.change_log import ChangeLogPage, ChangeLogRow
from app.features.param_console.services.like import escape_like


def write_log(
    db: Session,
    *,
    action_type: str,
    table_name: str,
    record_key: str,
    changed_by: str,
    change_note: str | None = None,
) -> None:
    """Append one row to the shared change_log table, in the same shape the
    VBA ConsoleCore.WriteLog procedure writes (see db/business-rules.md).

    The caller owns the transaction/commit boundary -- call this alongside
    the actual data change and commit both together, the same way every VBA
    *_Save procedure commits the data change and its log row as one unit.
    """
    db.add(
        ChangeLog(
            action_type=action_type[:10],
            db_name=get_settings().db_name,
            table_name=table_name[:64],
            record_key=record_key[:255],
            changed_by=changed_by[:50],
            change_note=(change_note[:500] if change_note else None),
        )
    )


@dataclass(frozen=True)
class ChangeLogFilter:
    """Everything left blank matches everything."""

    tables: Sequence[str] = ()
    # One record, together with its parts: "RO-01" also finds "RO-01|冷抽最終品"
    # (one tolerance), and a steel grade's name also finds "S45C|C" (one
    # element) -- but not "RO-012".
    record_key: str = ""
    action: str = ""
    # Part of the name: the same person is "王小明" here and "王小明 (帳號)"
    # in what Excel writes.
    changed_by: str = ""
    date_from: date | None = None
    date_to: date | None = None  # that whole day included
    # Words that all have to appear in the key or in the note.
    keyword: str = ""

    def conditions(self) -> list[ColumnElement[bool]]:
        found: list[ColumnElement[bool]] = []
        if self.tables:
            found.append(ChangeLog.table_name.in_(self.tables))
        if self.record_key:
            parts = f"{escape_like(self.record_key)}|%"
            found.append((ChangeLog.record_key == self.record_key) | ChangeLog.record_key.like(parts))
        if self.action:
            found.append(ChangeLog.action_type == self.action)
        if self.changed_by:
            found.append(ChangeLog.changed_by.contains(self.changed_by, autoescape=True))
        if self.date_from:
            found.append(ChangeLog.changed_at >= self.date_from)
        if self.date_to:
            found.append(ChangeLog.changed_at < self.date_to + timedelta(days=1))
        for word in self.keyword.split():
            found.append(
                ChangeLog.record_key.contains(word, autoescape=True)
                | ChangeLog.change_note.contains(word, autoescape=True)
            )
        return found


def list_change_log(
    db: Session, wanted: ChangeLogFilter, *, page: int = 1, page_size: int = 50
) -> ChangeLogPage:
    """Newest first, and as far back as there is anything. (Excel's own list
    only holds the newest 1000 rows, so that is all its filters can find.)"""
    page = max(page, 1)
    page_size = min(max(page_size, 1), 200)

    stmt = select(ChangeLog).where(*wanted.conditions())
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.scalars(
        stmt.order_by(ChangeLog.id.desc()).offset((page - 1) * page_size).limit(page_size)
    ).all()

    return ChangeLogPage(
        items=[ChangeLogRow.model_validate(row, from_attributes=True) for row in rows],
        total=total,
        page=page,
        page_size=page_size,
    )
