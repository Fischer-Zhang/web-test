"""Value conversion, change-detection, field/row validation and record-key
generation -- direct ports of VBA GridEngine.DbVal/Norm/CheckCell/CheckRow/
RecordKey. Keep this file's behaviour in lockstep with that module: it's the
one place the "is this edit even valid" and "did this cell actually change"
rules live, and both the generic grid pages and (later) the bespoke
steel-grade/tolerance forms lean on the same vocabulary of data_type codes.
"""
from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation

from app.services.grid_engine.config import FieldSpec, GridSpec

_TOKEN_RE = re.compile(r"\{([^}]*)\}")


def cell_text(value: object) -> str:
    if value is None:
        return ""
    return str(value).strip()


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
        try:
            return Decimal(s)
        except InvalidOperation:
            return None
    return s


def values_equal(data_type: str, a: object, b: object) -> bool:
    """Port of VBA GridEngine.Norm as used for change-detection: decide "did
    this cell actually change" / "does the submitted old value match what's
    really in the database" the same way regardless of whether a value is a
    Python Decimal (from the DB), a float, or a string (from the request
    body) -- e.g. Decimal('0.070') must compare equal to 0.07 or "0.07".
    """
    return db_val(data_type, a) == db_val(data_type, b)


def _fmt_num(value: float) -> str:
    return f"{value:g}"


def _group_value(value: object) -> Decimal | None:
    """db_val("N", ...) always returns a Decimal or None; this just gives
    mypy a precise enough type to compare the results with `>` below (its
    own return type is `object` since it's shared across data_type A/I/N/T).
    """
    result = db_val("N", value)
    return result if isinstance(result, Decimal) else None


def check_cell(field: FieldSpec, raw_value: object, who: str) -> str | None:
    """Port of VBA GridEngine.CheckCell. One bullet-point error line, or
    None if the cell is fine. Only ever checks one problem at a time, same
    as the VBA original (whichever applies first)."""
    s = cell_text(raw_value)

    if s == "":
        return f"‧{who}：{field.label} 不可空白" if field.is_required else None

    if field.data_type == "A":
        if s not in ("啟用", "停用"):
            return f"‧{who}：{field.label} 只能是啟用或停用"
        return None

    if field.data_type in ("I", "N"):
        try:
            d = Decimal(s)
        except InvalidOperation:
            return f"‧{who}：{field.label} 必須是數字"
        if field.data_type == "I" and d != d.to_integral_value():
            return f"‧{who}：{field.label} 必須是整數"
        if field.min_value is not None and d < Decimal(str(field.min_value)):
            return f"‧{who}：{field.label} 不可小於 {_fmt_num(field.min_value)}"
        if field.max_value is not None and d > Decimal(str(field.max_value)):
            return f"‧{who}：{field.label} 不可大於 {_fmt_num(field.max_value)}"
        return None

    if field.data_type == "T":
        if len(s) > 500:
            return f"‧{who}：{field.label} 超過 500 字"
        if field.list_values and s not in field.list_values:
            return f"‧{who}：{field.label} 只能是：{'、'.join(field.list_values)}"
        return None

    return None


def check_row(spec: GridSpec, values: dict[str, object], who: str) -> list[str]:
    """Port of VBA GridEngine.CheckRow. For every order_group among this
    grid's fields: (a) if any member has group_required set, at least one
    field in the group must be filled (e.g. anneal_cus's size_min_mm/
    size_max_mm -- at least one bound), and (b) members must not decrease as
    order_seq increases (e.g. HRB 下限 <= HRB 中心 <= HRB 上限).
    """
    errors: list[str] = []
    groups: dict[str, list[FieldSpec]] = {}
    for f in spec.fields:
        if f.order_group:
            groups.setdefault(f.order_group, []).append(f)

    for group_fields in groups.values():
        ordered = sorted(group_fields, key=lambda f: f.order_seq or 0)
        parsed = [(f, _group_value(values.get(f.column_name))) for f in ordered]

        if any(f.group_required for f, _ in parsed) and not any(v is not None for _, v in parsed):
            names = "、".join(f"「{f.label}」" for f, _ in parsed)
            errors.append(f"‧{who}：{names} 至少要填一個")

        for idx, (f_i, v_i) in enumerate(parsed):
            if v_i is None:
                continue
            for f_j, v_j in parsed[idx + 1 :]:
                if v_j is not None and v_i > v_j:
                    errors.append(f"‧{who}：「{f_i.label}」不可大於「{f_j.label}」")

    return errors


def compute_record_key(spec: GridSpec, values: dict[str, object]) -> str:
    """Port of VBA GridEngine.RecordKey. With no key_format configured, the
    fallback is every is_key column's text, joined with '|'. With a
    key_format (e.g. anneal_cus's
    "{customer_product}|{model_category}|{steel_grade}|{size_min_mm~size_max_mm}|{anneal_pass_no}"),
    a token written {a~b} collapses to whichever of a/b is filled when the
    other is blank (a single-point size with no lower bound) -- confirmed
    against a real change_log sample: "上銀-滑軌|NR12|S55C|16|1".
    """
    if not spec.key_format:
        return "|".join(cell_text(values.get(f.column_name)) for f in spec.fields if f.is_key)

    def _replace(m: re.Match[str]) -> str:
        token = m.group(1)
        if "~" in token:
            a_col, b_col = (t.strip() for t in token.split("~", 1))
            a, b = cell_text(values.get(a_col)), cell_text(values.get(b_col))
            if not a:
                return b
            if not b:
                return a
            return f"{a}~{b}"
        return cell_text(values.get(token.strip()))

    return _TOKEN_RE.sub(_replace, spec.key_format)
