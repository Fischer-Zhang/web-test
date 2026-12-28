"""Loads one grid's configuration from console_grids/console_fields -- the
same single source of truth the Excel/VBA GridEngine module reads (see
db/business-rules.md). Port of VBA GridEngine.Grid_Config/GDef/CheckSchema.
"""
from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from decimal import Decimal

from fastapi import HTTPException, status
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.features.param_console.services.number_rules import NumberRule, as_decimal

_IDENT_RE = re.compile(r"^[A-Za-z0-9_]+$")

# Every grid table is expected to carry these three audit columns (confirmed
# against the real schema for all 7 in-scope tables -- see
# db/schema_reference.sql), the same assumption VBA's CheckSchema makes.
_REQUIRED_AUDIT_COLUMNS = ("created_at", "updated_at", "updated_by")


def valid_ident(name: str | None) -> bool:
    """Port of VBA GridEngine.ValidIdent. table_name/column_name come from
    console_grids/console_fields, not a fixed Python constant, so they end up
    interpolated into raw SQL identifiers (MySQL can't parameterize those) --
    this is the only thing standing between a bad config row and SQL
    injection. Called for every such value before it is ever used in a query.
    """
    return name is not None and bool(_IDENT_RE.fullmatch(name))


@dataclass(frozen=True)
class ColumnInfo:
    """What the real table column can hold, read from information_schema.

    console_fields only says what the page should accept, and the two don't
    always agree: anneal_cus calls HRB 下限 optional while the column is NOT
    NULL, and no text field states a length. Checking against the column
    itself is what turns those into a message naming the cell, instead of a
    database error.
    """

    nullable: bool = True
    max_length: int | None = None  # text columns
    # Number columns: how many decimals are stored, and the storable range.
    decimals: int | None = None
    min_value: Decimal | None = None
    max_value: Decimal | None = None


@dataclass(frozen=True)
class FieldSpec:
    column_name: str
    label: str
    data_type: str  # A(ctive toggle) / I(nteger) / N(umeric) / T(ext) / C(omputed, read-only)
    edit_mode: str  # Y (editable on existing rows) / N (never) / NEW (only when inserting)
    is_required: bool
    min_value: float | None
    max_value: float | None
    is_key: bool
    select_expr: str | None
    list_values: tuple[str, ...] | None
    order_group: str | None
    order_seq: int | None
    group_required: bool
    width: float | None = None
    # None for a computed field, which has no column of its own.
    column: ColumnInfo | None = None

    @property
    def must_fill(self) -> bool:
        """Can't be left blank: either the page says so, or the column is NOT
        NULL. (Text is the exception: a NOT NULL text column that the page
        calls optional stores a blank as '' -- see logic.bind_value.)"""
        if self.is_required:
            return True
        return self.column is not None and not self.column.nullable and self.data_type != "T"

    @property
    def number_rule(self) -> NumberRule:
        """The configured limits, tightened to what the column can store."""
        column = self.column or ColumnInfo()
        lows = [v for v in (self.min_value, column.min_value) if v is not None]
        highs = [v for v in (self.max_value, column.max_value) if v is not None]
        return NumberRule(
            low=max(map(as_decimal, lows), default=None),
            high=min(map(as_decimal, highs), default=None),
            decimals=0 if self.data_type == "I" else column.decimals,
        )

    @property
    def editable_on_update(self) -> bool:
        return self.edit_mode == "Y"

    @property
    def editable_on_insert(self) -> bool:
        return self.edit_mode in ("Y", "NEW")


@dataclass(frozen=True)
class GridSpec:
    grid_code: str
    title: str
    subtitle: str | None
    table_name: str
    from_clause: str
    order_by: str | None
    key_format: str | None
    log_name: str
    fields: tuple[FieldSpec, ...]
    # Every column of the table (lower-case name), including the ones that
    # are not on the page.
    columns: Mapping[str, ColumnInfo] = field(default_factory=dict)

    def field_named(self, column_name: str) -> FieldSpec | None:
        return next((f for f in self.fields if f.column_name == column_name), None)

    @property
    def labels(self) -> dict[str, str]:
        return {f.column_name: f.label for f in self.fields}


def load_grid_spec(db: Session, grid_code: str) -> GridSpec:
    grid_row = (
        db.execute(
            text(
                "SELECT title, subtitle, table_name, from_clause, order_by, key_format, log_name "
                "FROM console_grids WHERE grid_code = :gc AND is_active = 1"
            ),
            {"gc": grid_code},
        )
        .mappings()
        .first()
    )
    if grid_row is None:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND, f"找不到通用表格「{grid_code}」的設定（console_grids）。"
        )

    table_name = grid_row["table_name"]
    if not valid_ident(table_name):
        raise HTTPException(
            status.HTTP_500_INTERNAL_SERVER_ERROR,
            f"console_grids「{grid_code}」的 table_name「{table_name}」只能用英數與底線。",
        )

    field_rows = (
        db.execute(
            text(
                "SELECT column_name, label, data_type, edit_mode, is_required, min_value, max_value, "
                "is_key, select_expr, list_values, order_group, order_seq, group_required, width "
                "FROM console_fields WHERE grid_code = :gc AND is_active = 1 ORDER BY sort_order, id"
            ),
            {"gc": grid_code},
        )
        .mappings()
        .all()
    )
    if not field_rows:
        raise HTTPException(
            status.HTTP_500_INTERNAL_SERVER_ERROR,
            f"通用表格「{grid_code}」在 console_fields 沒有任何欄位。",
        )

    columns = _load_columns(db, table_name)

    fields: list[FieldSpec] = []
    for row in field_rows:
        data_type = (row["data_type"] or "").upper()
        column_name = row["column_name"]
        if data_type != "C" and not valid_ident(column_name):
            raise HTTPException(
                status.HTTP_500_INTERNAL_SERVER_ERROR,
                f"console_fields「{grid_code}」的欄位名稱「{column_name}」只能用英數與底線。",
            )
        list_values = None
        if row["list_values"]:
            list_values = tuple(v.strip() for v in row["list_values"].split(",") if v.strip())
        fields.append(
            FieldSpec(
                column_name=column_name,
                label=row["label"],
                data_type=data_type,
                edit_mode=(row["edit_mode"] or "N").upper(),
                is_required=bool(row["is_required"]),
                min_value=float(row["min_value"]) if row["min_value"] is not None else None,
                max_value=float(row["max_value"]) if row["max_value"] is not None else None,
                is_key=bool(row["is_key"]),
                select_expr=row["select_expr"],
                list_values=list_values,
                order_group=row["order_group"],
                order_seq=row["order_seq"],
                group_required=bool(row["group_required"]),
                width=float(row["width"]) if row["width"] is not None else None,
                column=columns.get((column_name or "").lower()) if data_type != "C" else None,
            )
        )

    if not any(f.is_key for f in fields):
        raise HTTPException(
            status.HTTP_500_INTERNAL_SERVER_ERROR,
            f"通用表格「{grid_code}」沒有任何識別欄位（is_key），無法判斷哪一列是哪一列。",
        )

    spec = GridSpec(
        grid_code=grid_code,
        title=grid_row["title"],
        subtitle=grid_row["subtitle"],
        table_name=table_name,
        from_clause=grid_row["from_clause"] or f"{table_name} p",
        order_by=grid_row["order_by"],
        key_format=grid_row["key_format"],
        log_name=grid_row["log_name"] or grid_row["title"],
        fields=tuple(fields),
        columns=columns,
    )
    _check_table_schema(spec)
    return spec


_INTEGER_LIMITS = {
    "tinyint": 2**7 - 1,
    "smallint": 2**15 - 1,
    "mediumint": 2**23 - 1,
    "int": 2**31 - 1,
    "bigint": 2**63 - 1,
}


def _load_columns(db: Session, table_name: str) -> dict[str, ColumnInfo]:
    rows = db.execute(
        text(
            "SELECT COLUMN_NAME, IS_NULLABLE, DATA_TYPE, COLUMN_TYPE, CHARACTER_MAXIMUM_LENGTH, "
            "NUMERIC_PRECISION, NUMERIC_SCALE FROM information_schema.COLUMNS "
            "WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = :t"
        ),
        {"t": table_name},
    ).all()
    columns: dict[str, ColumnInfo] = {}
    for name, nullable, data_type, column_type, max_length, precision, scale in rows:
        data_type = str(data_type).lower()
        unsigned = "unsigned" in str(column_type).lower()
        decimals: int | None = None
        max_value: Decimal | None = None
        min_value: Decimal | None = None
        if data_type == "decimal":
            decimals = int(scale)
            max_value = (Decimal(10) ** int(precision) - 1).scaleb(-decimals)
            min_value = Decimal(0) if unsigned else -max_value
        elif data_type in _INTEGER_LIMITS:
            limit = _INTEGER_LIMITS[data_type]
            decimals = 0
            max_value = Decimal(limit * 2 + 1 if unsigned else limit)
            min_value = Decimal(0) if unsigned else Decimal(-limit - 1)
        columns[str(name).lower()] = ColumnInfo(
            nullable=str(nullable).upper() == "YES",
            max_length=int(max_length) if max_length is not None else None,
            decimals=decimals,
            min_value=min_value,
            max_value=max_value,
        )
    return columns


def _check_table_schema(spec: GridSpec) -> None:
    """Port of VBA GridEngine.CheckSchema: confirm the configured table
    actually exists and has every non-computed column console_fields expects
    (plus the 3 audit columns), so a stale/typo'd config row fails with a
    clear message instead of a raw SQL error the first time it's used.
    """
    if not spec.columns:
        raise HTTPException(
            status.HTTP_500_INTERNAL_SERVER_ERROR,
            f"資料庫中找不到資料表 {spec.table_name}（通用表格「{spec.grid_code}」）。",
        )
    missing = [
        f.column_name for f in spec.fields if f.data_type != "C" and f.column_name.lower() not in spec.columns
    ]
    missing += [c for c in _REQUIRED_AUDIT_COLUMNS if c not in spec.columns]
    if missing:
        raise HTTPException(
            status.HTTP_500_INTERNAL_SERVER_ERROR,
            f"{spec.table_name} 缺少欄位：{' '.join(missing)}（請檢查 console_fields 設定或資料表）",
        )
