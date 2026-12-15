from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.legacy import ChangeLog
from app.schemas.change_log import ChangeLogPage, ChangeLogRow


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


def list_change_log(
    db: Session, *, table_name: str | None = None, page: int = 1, page_size: int = 50
) -> ChangeLogPage:
    """Mirrors the Excel 修改紀錄 page: newest first, optionally filtered to
    one table. VBA's own list caps at 1000 rows with no further paging; this
    adds real pagination instead since the web page has no reason to copy
    that particular limitation.
    """
    page = max(page, 1)
    page_size = min(max(page_size, 1), 200)
    offset = (page - 1) * page_size

    stmt = select(ChangeLog)
    if table_name:
        stmt = stmt.where(ChangeLog.table_name == table_name)

    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.scalars(stmt.order_by(ChangeLog.id.desc()).offset(offset).limit(page_size)).all()

    return ChangeLogPage(
        items=[ChangeLogRow.model_validate(row, from_attributes=True) for row in rows],
        total=total,
        page=page,
        page_size=page_size,
    )
