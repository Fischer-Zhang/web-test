"""Value conversion, change-detection, field/row validation and record-key
generation -- ports of VBA GridEngine.DbVal/Norm/CheckCell/CheckRow/
RecordKey, plus the checks Excel leaves to the database (text length, number
of decimals, NOT NULL). This is the one place the "is this edit even valid"
and "did this cell actually change" rules live.
"""
from __future__ import annotations

import re
from collections.abc import Collection, Mapping
from decimal import Decimal, InvalidOperation

from app.features.param_console.services.formatting import number_text
from app.features.param_console.services.grid_engine.config import FieldSpec, GridSpec

_TOKEN_RE = re.compile(r"\{([^}]*)\}")

ACTIVE_COLUMN = "is_active"


def cell_text(value: object) -> str:
    if value is None:
        return ""
    return str(value).strip()


def is_active(values: Mapping[str, object]) -> bool:
    """For a row as the page has it, i.e. with 啟用/停用 instead of 1/0."""
    return cell_text(values.get(ACTIVE_COLUMN)) != "停用"


def parse_number(text: str) -> Decimal | None:
    """None when it isn't a number. "NaN"/"Infinity" and "1_000" are things
    Decimal() accepts but nobody means as a parameter value."""
    if "_" in text:
        return None
    try:
        d = Decimal(text)
    except InvalidOperation:
        return None
    return d if d.is_finite() else None


def db_val(data_type: str, value: object) -> object:
    """Port of VBA GridEngine.DbVal: convert a submitted/loaded field value
    into what actually gets bound to a SQL parameter (or compared) for a
    column of this data_type. Returns None, a Decimal (I/N), an int 0/1 (A),
    or a str (T/C).
    """
    s = cell_text(value)
    if s == "":
        return None
    if data_type == "A":
        # VBA: IIf(s = "停用", 0, 1) -- anything that isn't literally "停用"
        # (including "啟用" or stray text) counts as active. Kept as-is.
        return 0 if s == "停用" else 1
    if data_type in ("I", "N"):
        return parse_number(s)
    return s


def bind_value(field: FieldSpec, value: object) -> object:
    """db_val() for a column that is about to be written: a blank in a text
    column that can't be NULL (anneal_cus 型號／類別, which the page calls
    optional) is stored as an empty string instead of failing."""
    v = db_val(field.data_type, value)
    if v is None and field.data_type == "T" and field.column is not None and not field.column.nullable:
        return ""
    return v


def _comparable(data_type: str, value: object) -> object:
    s = cell_text(value)
    if s and data_type in ("I", "N"):
        d = parse_number(s)
        return s if d is None else d
    return s


def values_equal(data_type: str, a: object, b: object) -> bool:
    """Port of VBA GridEngine.Norm as used for change-detection: decide "did
    this cell actually change" the same way regardless of whether a value is
    a Python Decimal (from the DB), a float, or a string (from the request
    body) -- e.g. Decimal('0.070') must compare equal to 0.07 or "0.07".

    Text that is no number stays text here on purpose. Going through db_val()
    would turn "abc" into None, i.e. "still blank": the edit would be dropped
    without a word instead of answered with 必須是數字.
    """
    return _comparable(data_type, a) == _comparable(data_type, b)


def _group_value(value: object) -> Decimal | None:
    return parse_number(cell_text(value)) if cell_text(value) else None


def check_cell(field: FieldSpec, raw_value: object) -> str | None:
    """Port of VBA GridEngine.CheckCell, minus the row name. One problem at a
    time, same as the VBA original (whichever applies first), or None."""
    s = cell_text(raw_value)
    column = field.column

    if s == "":
        return f"{field.label} 不可空白" if field.must_fill else None

    if field.data_type == "A":
        return None if s in ("啟用", "停用") else f"{field.label} 只能是啟用或停用"

    if field.data_type in ("I", "N"):
        d = parse_number(s)
        if d is None:
            return f"{field.label} 必須是數字"
        problem = field.number_rule.problem(d)
        return f"{field.label} {problem}" if problem else None

    if field.data_type == "T":
        max_length = column.max_length if column is not None and column.max_length else 500
        if len(s) > max_length:
            return f"{field.label} 不可超過 {max_length} 個字（目前 {len(s)} 個）"
        if field.list_values and s not in field.list_values:
            return f"{field.label} 只能是：{'、'.join(field.list_values)}"
        return None

    return None


def check_row(
    spec: GridSpec, values: Mapping[str, object], *, groups: Collection[str] | None = None
) -> list[tuple[tuple[str, ...], str]]:
    """Port of VBA GridEngine.CheckRow. For every order_group among this
    grid's fields: (a) if any member has group_required set, at least one
    field in the group must be filled (e.g. anneal_cus's size_min_mm/
    size_max_mm -- at least one bound), and (b) members must not decrease as
    order_seq increases (e.g. HRB 下限 <= HRB 中心 <= HRB 上限).

    `groups` limits the check to those order_groups: when an existing row is
    edited, only the groups the edit touches are looked at, so that a row
    which already breaks a rule elsewhere (Excel writes to these tables too)
    can still be corrected one step at a time. The page doesn't send every
    column of an existing row either, and "at least one must be filled" can't
    be judged without all of them.

    Returns (columns involved, message) pairs.
    """
    problems: list[tuple[tuple[str, ...], str]] = []
    by_group: dict[str, list[FieldSpec]] = {}
    for f in spec.fields:
        if f.order_group and (groups is None or f.order_group in groups):
            by_group.setdefault(f.order_group, []).append(f)

    for group_fields in by_group.values():
        ordered = sorted(group_fields, key=lambda f: f.order_seq or 0)
        parsed = [(f, _group_value(values.get(f.column_name))) for f in ordered]

        # A member that must be filled anyway already gets its own "不可空白";
        # "at least one of" next to that would only be misleading.
        judgeable = groups is None or all(f.column_name in values for f, _ in parsed)
        if (
            judgeable
            and any(f.group_required for f, _ in parsed)
            and not any(f.must_fill for f, _ in parsed)
            and not any(v is not None for _, v in parsed)
        ):
            names = "、".join(f"「{f.label}」" for f, _ in parsed)
            problems.append((tuple(f.column_name for f, _ in parsed), f"{names} 至少要填一個"))

        for idx, (f_i, v_i) in enumerate(parsed):
            if v_i is None:
                continue
            for f_j, v_j in parsed[idx + 1 :]:
                if v_j is not None and v_i > v_j:
                    problems.append(
                        ((f_i.column_name, f_j.column_name), f"「{f_i.label}」不可大於「{f_j.label}」")
                    )

    return problems


def compute_record_key(spec: GridSpec, values: Mapping[str, object]) -> str:
    """Port of VBA GridEngine.RecordKey. With no key_format configured, the
    fallback is every is_key column's text, joined with '|'. With a
    key_format (e.g. anneal_cus's
    "{customer_product}|{model_category}|{steel_grade}|{size_min_mm~size_max_mm}|{anneal_pass_no}"),
    a token written {a~b} collapses to whichever of a/b is filled when the
    other is blank (a single-point size with no lower bound).

    Numbers are written without trailing zeros ("16", never the "16.0" a
    DECIMAL column turns into on its way through a float): that is what Excel
    writes to change_log and what v_param_overview builds its item_key from,
    and the three have to match for "show this row's history" and "open this
    row from 總覽" to work.
    """
    numeric = {f.column_name for f in spec.fields if f.data_type in ("I", "N")}

    def text_of(column: str) -> str:
        value = values.get(column)
        return number_text(value) if column in numeric else cell_text(value)

    if not spec.key_format:
        return "|".join(text_of(f.column_name) for f in spec.fields if f.is_key)

    def _replace(m: re.Match[str]) -> str:
        token = m.group(1)
        if "~" in token:
            a_col, b_col = (t.strip() for t in token.split("~", 1))
            a, b = text_of(a_col), text_of(b_col)
            if not a:
                return b
            if not b:
                return a
            return f"{a}~{b}"
        return text_of(token.strip())

    return _TOKEN_RE.sub(_replace, spec.key_format)
