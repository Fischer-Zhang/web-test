"""Top-level operations used by the /api/grids routes: load a grid's schema,
list its rows, and save a batch of inserts/updates. Port of VBA GridEngine's
Grid_Config+GDef (-> config.load_grid_spec), DoLoad (-> list_rows) and
DoSave (-> save_rows).
"""
from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Any, cast

from sqlalchemy import text
from sqlalchemy.engine import CursorResult
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.schemas.grid import GridSaveRow
from app.services.change_log import write_log
from app.services.grid_engine.config import FieldSpec, GridSpec, load_grid_spec
from app.services.grid_engine.errors import GridConflictError, GridValidationError
from app.services.grid_engine.logic import (
    cell_text,
    check_cell,
    check_row,
    compute_record_key,
    db_val,
    values_equal,
)


def jsonable(value: Any) -> Any:
    """Decimal/datetime/date come back from PyMySQL for DECIMAL/DATETIME
    columns and aren't directly JSON-serialisable the way FastAPI's default
    response path expects for a loose dict (unlike a typed Pydantic field,
    which would coerce them); convert explicitly instead of relying on that.
    """
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    return value


def _select_columns_sql(spec: GridSpec) -> str:
    parts = []
    for f in spec.fields:
        if f.data_type == "A":
            parts.append(
                f"CASE WHEN p.`{f.column_name}` = 1 THEN '啟用' ELSE '停用' END AS `{f.column_name}`"
            )
        elif f.select_expr:
            parts.append(f"({f.select_expr}) AS `{f.column_name}`")
        elif f.data_type == "C":
            parts.append(f"NULL AS `{f.column_name}`")
        else:
            parts.append(f"p.`{f.column_name}` AS `{f.column_name}`")
    return ", ".join(parts)


# Confirmed orphaned/retired config (see db/business-rules.md): its
# console_fields reference columns that don't exist in any real table. Its
# own is_active flag is unconfirmed, so this exclusion doesn't rely on it.
_EXCLUDED_GRID_CODES = ("anneal_std",)


def list_grids(db: Session) -> list[dict[str, Any]]:
    rows = (
        db.execute(
            text(
                "SELECT grid_code, title, subtitle FROM console_grids "
                "WHERE is_active = 1 AND grid_code NOT IN :excluded ORDER BY title"
            ),
            {"excluded": _EXCLUDED_GRID_CODES},
        )
        .mappings()
        .all()
    )
    return [dict(row) for row in rows]


def get_schema(db: Session, grid_code: str) -> GridSpec:
    return load_grid_spec(db, grid_code)


def list_rows(db: Session, grid_code: str) -> tuple[GridSpec, list[dict[str, Any]]]:
    spec = load_grid_spec(db, grid_code)
    sql = f"SELECT {_select_columns_sql(spec)} FROM {spec.from_clause}"
    if spec.order_by:
        sql += f" ORDER BY {spec.order_by}"
    rows = db.execute(text(sql)).mappings().all()

    out: list[dict[str, Any]] = []
    for row in rows:
        row_dict = {k: jsonable(v) for k, v in row.items()}
        row_dict["_record_key"] = compute_record_key(spec, row_dict)
        out.append(row_dict)
    return spec, out


def save_rows(db: Session, grid_code: str, rows: list[GridSaveRow], *, acting_user: str) -> dict[str, int]:
    spec = load_grid_spec(db, grid_code)
    update_fields = [f for f in spec.fields if f.editable_on_update]
    insert_fields = [f for f in spec.fields if f.editable_on_insert]

    errors: list[str] = []
    seen_keys: set[str] = set()
    to_insert: list[dict[str, Any]] = []
    # (values, snapshot, changed_fields)
    to_update: list[tuple[dict[str, Any], dict[str, Any], list[FieldSpec]]] = []

    for idx, row in enumerate(rows):
        who = f"第 {idx + 1} 筆" + ("（新增）" if row.is_new else "")

        if row.is_new:
            non_blank = any(
                cell_text(row.values.get(f.column_name)) for f in insert_fields if f.data_type != "A"
            )
            if not non_blank:
                continue  # an all-blank "new" row isn't really a new entry (matches VBA)

            for f in insert_fields:
                err = check_cell(f, row.values.get(f.column_name), who)
                if err:
                    errors.append(err)
            errors.extend(check_row(spec, row.values, who))

            key = compute_record_key(spec, row.values)
            if key in seen_keys:
                errors.append(f"‧{who}：識別資料與既有資料重複（{key}）")
            else:
                seen_keys.add(key)
            to_insert.append(row.values)
            continue

        if row.snapshot is None:
            errors.append(f"‧{who}：缺少原始資料，無法判斷是否有衝突，請重新整理後再試。")
            continue

        changed_fields = [
            f
            for f in update_fields
            if not values_equal(f.data_type, row.values.get(f.column_name), row.snapshot.get(f.column_name))
        ]
        if not changed_fields:
            continue
        for f in changed_fields:
            err = check_cell(f, row.values.get(f.column_name), who)
            if err:
                errors.append(err)
        errors.extend(check_row(spec, row.values, who))
        to_update.append((row.values, row.snapshot, changed_fields))

    if errors:
        raise GridValidationError(errors)
    if not to_insert and not to_update:
        return {"inserted": 0, "updated": 0}

    # ---- write, all inside one transaction; any conflict/duplicate rolls
    # ---- EVERYTHING in this call back, matching VBA GridEngine.DoSave
    # ---- exactly (confirmed from its source: the conflict/dup check for
    # ---- updates happens before any insert or change_log write, and a
    # ---- single bad row there aborts the whole batch) ----
    conflicts: list[str] = []
    duplicates: list[str] = []
    log_rows: list[tuple[str, str, str, str]] = []  # action, record_key, label, note

    key_fields = [f for f in spec.fields if f.is_key]

    for values, snapshot, changed_fields in to_update:
        set_clauses = [f"`{f.column_name}` = :set_{f.column_name}" for f in changed_fields]
        params: dict[str, Any] = {
            f"set_{f.column_name}": db_val(f.data_type, values.get(f.column_name)) for f in changed_fields
        }
        where_clauses = []
        for f in key_fields:
            where_clauses.append(f"`{f.column_name}` <=> :where_{f.column_name}")
            params[f"where_{f.column_name}"] = db_val(f.data_type, snapshot.get(f.column_name))
        for f in changed_fields:
            where_clauses.append(f"`{f.column_name}` <=> :whereold_{f.column_name}")
            params[f"whereold_{f.column_name}"] = db_val(f.data_type, snapshot.get(f.column_name))
        params["acting_user"] = acting_user

        sql = (
            f"UPDATE `{spec.table_name}` SET {', '.join(set_clauses)}, "
            "`updated_by` = :acting_user, `updated_at` = NOW() "
            f"WHERE {' AND '.join(where_clauses)}"
        )
        record_key = compute_record_key(spec, snapshot)
        # UPDATE via text() always returns a CursorResult (.rowcount is valid
        # at runtime); Session.execute()'s declared return type is the more
        # general Result, so tell mypy what we already know is true here.
        result = cast(CursorResult, db.execute(text(sql), params))
        if result.rowcount == 0:
            conflicts.append(record_key)
        elif result.rowcount > 1:
            duplicates.append(f"{record_key}（{result.rowcount} 筆）")
        else:
            for f in changed_fields:
                old_v, new_v = snapshot.get(f.column_name), values.get(f.column_name)
                if f.data_type == "A":
                    action = "停用" if cell_text(new_v) == "停用" else "啟用"
                else:
                    action = "修改"
                note = f"{f.label} 原值 {cell_text(old_v)}->{cell_text(new_v)}"
                log_rows.append((action, record_key, spec.table_name, note))

    if conflicts or duplicates:
        db.rollback()
        raise GridConflictError(conflicts, duplicates)

    for values in to_insert:
        cols = [f.column_name for f in insert_fields]
        placeholders = [f":{c}" for c in cols]
        params = {f.column_name: db_val(f.data_type, values.get(f.column_name)) for f in insert_fields}
        params["acting_user"] = acting_user
        sql = (
            f"INSERT INTO `{spec.table_name}` "
            f"({', '.join(f'`{c}`' for c in cols)}, `created_at`, `updated_at`, `updated_by`) "
            f"VALUES ({', '.join(placeholders)}, NOW(), NOW(), :acting_user)"
        )
        try:
            db.execute(text(sql), params)
        except IntegrityError:
            db.rollback()
            key = compute_record_key(spec, values)
            raise GridConflictError([], [f"{key}（資料庫中已有相同資料）"]) from None
        log_rows.append(("新增", compute_record_key(spec, values), spec.table_name, f"新增{spec.log_name}"))

    for action, record_key, table_name, note in log_rows:
        write_log(
            db,
            action_type=action,
            table_name=table_name,
            record_key=record_key,
            changed_by=acting_user,
            change_note=note,
        )

    db.commit()
    return {"inserted": len(to_insert), "updated": len(to_update)}
