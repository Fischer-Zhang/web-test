from __future__ import annotations

from typing import Any

from pydantic import BaseModel


class GridListItem(BaseModel):
    grid_code: str
    title: str
    subtitle: str | None
    # Lets the pages turn a table name (in change_log, 總覽 and 管理項目) into
    # this title and a link.
    table_name: str


class GridFieldSchema(BaseModel):
    column_name: str
    label: str
    data_type: str
    edit_mode: str
    # Must be filled: marked required in console_fields, or the column simply
    # can't be NULL (see FieldSpec.must_fill).
    is_required: bool
    min_value: float | None
    max_value: float | None
    is_key: bool
    list_values: list[str] | None
    order_group: str | None
    order_seq: int | None
    group_required: bool
    # Column width in Excel characters (console_fields.width).
    width: float | None
    # What the column can store: characters for text, decimals for numbers.
    max_length: int | None
    decimals: int | None


class GridRange(BaseModel):
    """The two columns that say which sizes a row is for: low < size <= high."""

    low: str
    high: str


class GridSchemaResponse(BaseModel):
    grid_code: str
    title: str
    subtitle: str | None
    fields: list[GridFieldSchema]
    size_range: GridRange | None


class GridRowsResponse(BaseModel):
    grid_code: str
    rows: list[dict[str, Any]]


class GridSaveRow(BaseModel):
    is_new: bool
    # Current (possibly edited) value for every column with edit_mode in
    # ('Y','NEW') on a new row, or just 'Y' on an existing one.
    values: dict[str, Any]
    # Required when is_new=False: the exact values as loaded, for every
    # is_key column (to locate the row) and every edit_mode='Y' column (to
    # detect what changed and build the old-value-match WHERE condition).
    # See app/services/grid_engine/service.py:save_rows.
    snapshot: dict[str, Any] | None = None


class GridSaveRequest(BaseModel):
    rows: list[GridSaveRow]


class GridSaveResult(BaseModel):
    inserted: int
    updated: int
    # Saved, but worth a look (e.g. a size that no active row covers).
    warnings: list[str] = []
