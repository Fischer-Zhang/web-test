from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel


class ChangeLogRow(BaseModel):
    id: int
    action_type: str
    table_name: str
    record_key: str
    changed_by: str
    change_note: str | None
    changed_at: datetime


class ChangeLogPage(BaseModel):
    items: list[ChangeLogRow]
    total: int
    page: int
    page_size: int
