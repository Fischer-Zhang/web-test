from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel


class OverviewRow(BaseModel):
    """One row of v_param_overview (see db/business-rules.md section 5 for
    exactly which 3 categories this view covers -- it's narrower than it
    looks from the Excel 總覽 page alone)."""

    item_key: str | None
    status: str
    category: str
    subcategory: str
    target: str | None
    item: str | None
    range_text: str | None
    value_text: str | None
    unit: str | None
    source_table: str
    source_id: int | None
    updated_by: str | None
    updated_at: datetime


class OverviewPage(BaseModel):
    items: list[OverviewRow]
    total: int
    page: int
    page_size: int
