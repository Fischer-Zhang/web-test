"""Top-level operations used by routes/grids.py: load a grid's schema,
list its rows, and save a batch of inserts/updates. Port of VBA GridEngine's
Grid_Config+GDef (-> config.load_grid_spec), DoLoad (-> list_rows) and
DoSave (-> save_rows).
"""
from __future__ import annotations

from collections.abc import Collection, Iterator, Mapping
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from functools import partial
from typing import Any, cast

from sqlalchemy import text
from sqlalchemy.engine import CursorResult
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.features.param_console.schemas.grid import GridSaveRow
from app.features.param_console.services.change_log import write_log
from app.features.param_console.services.formatting import change_note, fit, number_text
from app.features.param_console.services.grid_engine.config import FieldSpec, GridSpec, load_grid_spec
from app.features.param_console.services.grid_engine.logic import (
    ACTIVE_COLUMN,
    bind_value,
    cell_text,
    check_cell,
    check_row,
    compute_record_key,
    db_val,
    is_active,
    values_equal,
)
from app.features.param_console.services.grid_engine.ranges import (
    RangeRule,
    describe_gaps,
    find_overlaps,
    range_of,
    rule_for,
    with_editable_ranges,
)
from app.features.param_console.services.grid_engine.tree import TreeRule, tree_problems, tree_rule_for
from app.services.db_errors import DbProblem, is_duplicate, refusals_explained
from app.services.save_errors import (
    ConflictReason,
    SaveConflictError,
    SaveIssue,
    SaveValidationError,
)


@dataclass(frozen=True)
class GridSaveOutcome:
    inserted: int
    updated: int
    # Worth a look, but not wrong: sizes that no active row covers.
    warnings: list[str]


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
                "SELECT grid_code, title, subtitle, table_name FROM console_grids "
                "WHERE is_active = 1 AND grid_code NOT IN :excluded ORDER BY title"
            ),
            {"excluded": _EXCLUDED_GRID_CODES},
        )
        .mappings()
        .all()
    )
    return [dict(row) for row in rows]


def _load_spec(db: Session, grid_code: str) -> GridSpec:
    return with_editable_ranges(load_grid_spec(db, grid_code))


def get_schema(db: Session, grid_code: str) -> GridSpec:
    return _load_spec(db, grid_code)


def list_rows(db: Session, grid_code: str) -> tuple[GridSpec, list[dict[str, Any]]]:
    spec = _load_spec(db, grid_code)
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


@dataclass
class _Insert:
    row: int
    name: str
    values: dict[str, Any]


@dataclass
class _Update:
    row: int
    name: str  # the record key, as loaded
    values: dict[str, Any]
    snapshot: dict[str, Any]
    changed: list[FieldSpec]

    @property
    def merged(self) -> dict[str, Any]:
        """The row after the save, as far as the page knows it: the columns
        that can only be filled in when a row is added, and don't identify
        it, are missing. See _load_row() for the complete row."""
        return {**self.snapshot, **self.values}


def _empty_range(spec: GridSpec, rule: RangeRule | None, values: Mapping[str, Any]) -> str | None:
    if rule is None or rule.single_sizes:
        return None
    covered = range_of(rule, values)
    if covered is None or covered.low != covered.high:
        return None
    low, high = spec.labels[rule.low], spec.labels[rule.high]
    return f"「{low}」必須小於「{high}」，否則沒有任何尺寸符合"


def _plan_save(spec: GridSpec, rows: list[GridSaveRow]) -> tuple[list[_Insert], list[_Update]]:
    """Work out what actually changed and check it, without touching the
    database. Raises SaveValidationError with every problem found."""
    update_fields = [f for f in spec.fields if f.editable_on_update]
    insert_fields = [f for f in spec.fields if f.editable_on_insert]
    range_rule = rule_for(spec)
    range_columns = (range_rule.low, range_rule.high) if range_rule else ()

    issues: list[SaveIssue] = []
    inserts: list[_Insert] = []
    updates: list[_Update] = []
    new_keys: dict[str, str] = {}

    for idx, row in enumerate(rows):
        if row.is_new:
            if not any(
                cell_text(row.values.get(f.column_name)) for f in insert_fields if f.data_type != "A"
            ):
                continue  # an all-blank "new" row isn't really a new entry (matches VBA)

            name = f"新增的第 {len(inserts) + 1} 筆"
            for f in insert_fields:
                problem = check_cell(f, row.values.get(f.column_name))
                if problem:
                    issues.append(SaveIssue(idx, name, (f.column_name,), problem))
            for columns, problem in check_row(spec, row.values):
                issues.append(SaveIssue(idx, name, columns, problem))
            empty = _empty_range(spec, range_rule, row.values)
            if empty:
                issues.append(SaveIssue(idx, name, range_columns, empty))

            key = compute_record_key(spec, row.values)
            if key in new_keys:
                key_columns = tuple(f.column_name for f in spec.fields if f.is_key)
                issues.append(SaveIssue(idx, name, key_columns, f"和{new_keys[key]}重複（{key}）"))
            else:
                new_keys[key] = name
            inserts.append(_Insert(idx, name, row.values))
            continue

        if row.snapshot is None:
            issues.append(
                SaveIssue(idx, f"第 {idx + 1} 筆", (), "缺少原始資料，無法判斷是否有衝突，請重新整理後再試。")
            )
            continue

        changed = [
            f
            for f in update_fields
            if not values_equal(f.data_type, row.values.get(f.column_name), row.snapshot.get(f.column_name))
        ]
        if not changed:
            continue
        update = _Update(idx, compute_record_key(spec, row.snapshot), row.values, row.snapshot, changed)
        for f in changed:
            problem = check_cell(f, row.values.get(f.column_name))
            if problem:
                issues.append(SaveIssue(idx, update.name, (f.column_name,), problem))
        # The key columns of an existing row aren't in `values` (the page
        # only sends what can be edited), so the row rules need the snapshot
        # merged in, and only the groups that were edited are looked at.
        groups = {f.order_group for f in changed if f.order_group}
        for columns, problem in check_row(spec, update.merged, groups=groups):
            issues.append(SaveIssue(idx, update.name, columns, problem))
        if any(f.column_name in range_columns for f in changed):
            empty = _empty_range(spec, range_rule, update.merged)
            if empty:
                issues.append(SaveIssue(idx, update.name, range_columns, empty))
        updates.append(update)

    if issues:
        raise SaveValidationError(issues)
    return inserts, updates


def _still_as_loaded(f: FieldSpec, loaded: object, param: str, params: dict[str, Any]) -> str:
    """SQL condition: the column still holds what the page loaded."""
    column = f"p.`{f.column_name}`"
    if f.data_type == "T":
        if cell_text(loaded) == "":
            # NULL and an empty string look the same on the page.
            return f"({column} IS NULL OR TRIM({column}) = '')"
        # Compared exactly as loaded: trimming it first would make a value
        # stored with a stray space impossible to ever edit.
        params[param] = str(loaded)
    else:
        params[param] = db_val(f.data_type, loaded)
    return f"{column} <=> :{param}"


def _load_row(db: Session, spec: GridSpec, values: Mapping[str, Any]) -> dict[str, Any]:
    """The row that `values` identifies as it is right now, our own
    uncommitted changes included. Rules that look at more than the edited
    cells need this: for an existing row the page sends only what can be
    edited or identifies it, so e.g. 形狀 and both sizes of R角大小 are
    simply not in the request."""
    params: dict[str, Any] = {}
    where = " AND ".join(
        _still_as_loaded(f, values.get(f.column_name), f.column_name, params) for f in spec.fields if f.is_key
    )
    sql = f"SELECT {_select_columns_sql(spec)} FROM {spec.from_clause} WHERE {where}"
    row = db.execute(text(sql), params).mappings().first()
    return dict(values) if row is None else {str(k): v for k, v in row.items()}


def _duplicate_error(
    db: Session, spec: GridSpec, row: int, name: str, values: Mapping[str, Any], problem: DbProblem
) -> SaveConflictError:
    columns, message = _duplicate_details(db, spec, values, problem.subject)
    return SaveConflictError(
        ConflictReason.duplicate,
        duplicates=[f"{name}：{message}"],
        issues=[SaveIssue(row, name, columns, message)],
    )


def _update_duplicate_error(db: Session, spec: GridSpec, u: _Update, problem: DbProblem) -> SaveConflictError:
    # Runs after the rollback, so the row is as it was loaded. It has what the
    # request doesn't (形狀 of R角大小) but the unique key may be about.
    values = {**_load_row(db, spec, u.snapshot), **u.values}
    return _duplicate_error(db, spec, u.row, u.name, values, problem)


def _write_update(db: Session, spec: GridSpec, u: _Update, *, updated_by: str) -> int:
    """How many rows were still as the page loaded them, and are changed now."""
    params: dict[str, Any] = {
        f"set_{f.column_name}": bind_value(f, u.values.get(f.column_name)) for f in u.changed
    }
    params["acting_user"] = updated_by
    set_clauses = [f"p.`{f.column_name}` = :set_{f.column_name}" for f in u.changed]
    key_fields = [f for f in spec.fields if f.is_key]
    where_clauses = [
        _still_as_loaded(f, u.snapshot.get(f.column_name), f"old_{f.column_name}", params)
        for f in dict.fromkeys([*key_fields, *u.changed])
    ]
    sql = (
        f"UPDATE `{spec.table_name}` p SET {', '.join(set_clauses)}, "
        "p.`updated_by` = :acting_user, p.`updated_at` = NOW() "
        f"WHERE {' AND '.join(where_clauses)}"
    )
    # UPDATE via text() always returns a CursorResult (.rowcount is valid
    # at runtime); Session.execute()'s declared return type is the more
    # general Result, so tell mypy what we already know is true here.
    return cast(CursorResult, db.execute(text(sql), params)).rowcount


def _write_updates(
    db: Session, spec: GridSpec, updates: list[_Update], *, updated_by: str
) -> Iterator[tuple[_Update, int]]:
    """Each update with the number of rows it changed. When one range moves to
    where another one is only just leaving, the unique key refuses it halfway
    although the end result is fine. MySQL then undoes just that statement, so
    it is tried again once the others are written; what is refused even then
    really is a duplicate."""
    waiting, stuck = updates, False
    while waiting:
        refused: list[_Update] = []
        for u in waiting:
            with refusals_explained(
                db,
                spec.labels,
                row=u.row,
                name=u.name,
                on_duplicate=partial(_update_duplicate_error, db, spec, u),
            ):
                try:
                    count = _write_update(db, spec, u, updated_by=updated_by)
                except IntegrityError as exc:
                    if stuck or not is_duplicate(exc):
                        raise
                    refused.append(u)
                    continue
            yield u, count
        stuck = len(refused) == len(waiting)
        waiting = refused


def _duplicate_details(
    db: Session, spec: GridSpec, values: Mapping[str, Any], index_name: str | None
) -> tuple[tuple[str, ...], str]:
    """Which columns collided, and with which row. The unique key that MySQL
    complains about is often not the identifying column (包裝方式 has one on
    the name as well), so "已有相同資料" alone would send people looking at
    the wrong cell."""
    columns = [
        str(c)
        for c in db.scalars(
            text(
                "SELECT COLUMN_NAME FROM information_schema.STATISTICS WHERE TABLE_SCHEMA = DATABASE() "
                "AND TABLE_NAME = :t AND INDEX_NAME = :i ORDER BY SEQ_IN_INDEX"
            ),
            {"t": spec.table_name, "i": index_name or ""},
        )
    ]
    fields = [spec.field_named(c) for c in columns]
    known = [f for f in fields if f is not None]
    if not known or len(known) != len(columns) or any(c not in values for c in columns):
        return (), "資料庫中已有相同資料"

    where = " AND ".join(f"p.`{f.column_name}` <=> :{f.column_name}" for f in known)
    existing = (
        db.execute(
            text(f"SELECT {_select_columns_sql(spec)} FROM {spec.from_clause} WHERE {where}"),
            {f.column_name: bind_value(f, values.get(f.column_name)) for f in known},
        )
        .mappings()
        .first()
    )
    names = "、".join(f"「{f.label}」" for f in known)
    if existing is None:  # the rollback took it away again: it was in this very save
        return tuple(columns), f"{names} 和這次一起儲存的另一筆相同"
    row = {str(k): v for k, v in existing.items()}
    key = compute_record_key(spec, row)
    same_row = key == compute_record_key(spec, values)
    message = "資料庫中已有這一筆" if same_row else f"{names} 和現有的「{key}」相同"
    if not is_active(row):
        message += "（目前是停用狀態，需要的話可以直接把它改回啟用）"
    return tuple(columns), message


@dataclass(frozen=True)
class _Written:
    """A row that this save added, or changed in a way some rule is about."""

    row: int
    name: str
    values: dict[str, Any]  # all of it, as it is now
    is_new: bool


def _written_rows(
    db: Session, spec: GridSpec, columns: Collection[str], inserts: list[_Insert], updates: list[_Update]
) -> list[_Written]:
    """The added rows, and those where one of `columns` was changed. Anything
    else is none of the rules' business: a problem that is already in the
    data must not get in the way of unrelated edits."""
    written = []
    for i in inserts:
        # As stored, i.e. without the spaces somebody typed around it.
        key = {f.column_name: bind_value(f, i.values.get(f.column_name)) for f in spec.fields if f.is_key}
        written.append(_Written(i.row, i.name, _load_row(db, spec, {**i.values, **key}), True))
    for u in updates:
        if any(f.column_name in columns for f in u.changed):
            written.append(_Written(u.row, u.name, _load_row(db, spec, u.merged), False))
    return written


def _check_ranges(db: Session, spec: GridSpec, rule: RangeRule, written: list[_Written]) -> list[SaveIssue]:
    issues: list[SaveIssue] = []
    reported: set[frozenset[str]] = set()
    for w in written:
        if not is_active(w.values):
            continue
        my_key = compute_record_key(spec, w.values)
        for overlap in find_overlaps(db, spec, rule, w.values):
            pair = frozenset((my_key, overlap.other_key))
            if pair in reported:
                continue
            reported.add(pair)
            issues.append(
                SaveIssue(
                    w.row,
                    w.name,
                    (rule.low, rule.high),
                    f"尺寸 {overlap.mine} 和啟用中的「{overlap.other_key}」（尺寸 {overlap.other}）重疊，"
                    "同一個尺寸會對到兩筆預設值",
                )
            )
    return issues


def _check_tree(db: Session, spec: GridSpec, rule: TreeRule, written: list[_Written]) -> list[SaveIssue]:
    return [
        SaveIssue(w.row, w.name, columns, message)
        for w in written
        for columns, message in tree_problems(db, spec, rule, w.values, is_new=w.is_new)
    ]


def save_rows(db: Session, grid_code: str, rows: list[GridSaveRow], *, acting_user: str) -> GridSaveOutcome:
    spec = _load_spec(db, grid_code)
    inserts, updates = _plan_save(spec, rows)
    if not inserts and not updates:
        return GridSaveOutcome(0, 0, [])

    # ---- write, all inside one transaction; any conflict/duplicate rolls
    # ---- EVERYTHING in this call back, matching VBA GridEngine.DoSave
    # ---- exactly (confirmed from its source: the conflict/dup check for
    # ---- updates happens before any insert or change_log write, and a
    # ---- single bad row there aborts the whole batch) ----
    conflicts: list[str] = []
    duplicates: list[str] = []
    issues: list[SaveIssue] = []
    log_rows: list[tuple[str, str, str]] = []  # action, record_key, note

    key_fields = [f for f in spec.fields if f.is_key]
    insert_fields = [f for f in spec.fields if f.editable_on_insert]
    # change_log keeps the full name; this column is often shorter.
    updated_by = fit(acting_user, spec.columns["updated_by"].max_length)

    for u, count in _write_updates(db, spec, updates, updated_by=updated_by):
        if count == 0:
            conflicts.append(u.name)
            changed_columns = tuple(f.column_name for f in u.changed)
            issues.append(SaveIssue(u.row, u.name, changed_columns, "已被其他人修改或刪除"))
        elif count > 1:
            message = f"資料庫裡有 {count} 筆同樣的資料，無法判斷要改哪一筆，請聯絡資料庫管理者"
            duplicates.append(f"{u.name}：{message}")
            issues.append(SaveIssue(u.row, u.name, tuple(f.column_name for f in key_fields), message))
        else:
            # Under the key it has from now on, like a renamed 公差段: that is
            # what 「看這一筆的修改紀錄」 looks for. The note has the old one.
            record_key = compute_record_key(spec, u.merged)
            for f in u.changed:
                old, new = u.snapshot.get(f.column_name), u.values.get(f.column_name)
                action = "修改"
                if f.data_type == "A":
                    action = "停用" if cell_text(new) == "停用" else "啟用"
                elif f.data_type in ("I", "N"):
                    old, new = number_text(old), number_text(new)
                log_rows.append((action, record_key, change_note(f.label, old, new)))

    if conflicts or duplicates:
        db.rollback()
        reason = ConflictReason.stale if conflicts else ConflictReason.duplicate
        raise SaveConflictError(reason, conflicts=conflicts, duplicates=duplicates, issues=issues)

    insert_columns = ", ".join(f"`{f.column_name}`" for f in insert_fields)
    placeholders = ", ".join(f":{f.column_name}" for f in insert_fields)
    insert_sql = (
        f"INSERT INTO `{spec.table_name}` ({insert_columns}, `created_at`, `updated_at`, `updated_by`) "
        f"VALUES ({placeholders}, NOW(), NOW(), :acting_user)"
    )
    for i in inserts:
        params = {f.column_name: bind_value(f, i.values.get(f.column_name)) for f in insert_fields}
        params["acting_user"] = updated_by
        with refusals_explained(
            db,
            spec.labels,
            row=i.row,
            name=i.name,
            on_duplicate=partial(_duplicate_error, db, spec, i.row, i.name, i.values),
        ):
            db.execute(text(insert_sql), params)
        log_rows.append(("新增", compute_record_key(spec, i.values), f"新增{spec.log_name}"))

    # ---- rules that need the other rows of the table: checked after the
    # ---- write (so rows of this same save see each other too), with locking
    # ---- reads, before anything is committed ----
    range_rule, tree_rule = rule_for(spec), tree_rule_for(spec)
    moved: list[_Written] = []
    broken_rules: list[SaveIssue] = []
    # Reading, so nothing can be a duplicate any more.
    with refusals_explained(
        db, spec.labels, on_duplicate=lambda _: SaveConflictError(ConflictReason.duplicate)
    ):
        if range_rule is not None:
            range_columns = {range_rule.low, range_rule.high, ACTIVE_COLUMN, *range_rule.scope}
            moved = _written_rows(db, spec, range_columns, inserts, updates)
            broken_rules += _check_ranges(db, spec, range_rule, moved)
        if tree_rule is not None:
            switched = _written_rows(db, spec, {ACTIVE_COLUMN}, inserts, updates)
            broken_rules += _check_tree(db, spec, tree_rule, switched)
    if broken_rules:
        db.rollback()
        raise SaveValidationError(broken_rules)

    for action, record_key, note in log_rows:
        write_log(
            db,
            action_type=action,
            table_name=spec.table_name,
            record_key=record_key,
            changed_by=acting_user,
            change_note=note,
        )

    warnings: list[str] = []
    if range_rule is not None:
        for m in moved:
            warnings += describe_gaps(db, spec, range_rule, m.values)

    db.commit()
    return GridSaveOutcome(len(inserts), len(updates), list(dict.fromkeys(warnings)))
