"""Loads one grid's configuration from console_grids/console_fields -- the
same single source of truth the Excel/VBA GridEngine module reads (see
db/business-rules.md). Port of VBA GridEngine.Grid_Config/GDef/CheckSchema.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from fastapi import HTTPException, status
from sqlalchemy import text
from sqlalchemy.orm import Session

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
    return name is not None and bool(_IDENT_RE.match(name))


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
                "is_key, select_expr, list_values, order_group, order_seq, group_required "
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
    )
    _check_table_schema(db, spec)
    return spec


def _check_table_schema(db: Session, spec: GridSpec) -> None:
    """Port of VBA GridEngine.CheckSchema: confirm the configured table
    actually exists and has every non-computed column console_fields expects
    (plus the 3 audit columns), so a stale/typo'd config row fails with a
    clear message instead of a raw SQL error the first time it's used.
    """
    have = {
        r[0].lower()
        for r in db.execute(
            text(
                "SELECT COLUMN_NAME FROM information_schema.COLUMNS "
                "WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = :t"
            ),
            {"t": spec.table_name},
        ).all()
    }
    if not have:
        raise HTTPException(
            status.HTTP_500_INTERNAL_SERVER_ERROR,
            f"資料庫中找不到資料表 {spec.table_name}（通用表格「{spec.grid_code}」）。",
        )
    missing = [f.column_name for f in spec.fields if f.data_type != "C" and f.column_name.lower() not in have]
    missing += [c for c in _REQUIRED_AUDIT_COLUMNS if c not in have]
    if missing:
        raise HTTPException(
            status.HTTP_500_INTERNAL_SERVER_ERROR,
            f"{spec.table_name} 缺少欄位：{' '.join(missing)}（請檢查 console_fields 設定或資料表）",
        )
