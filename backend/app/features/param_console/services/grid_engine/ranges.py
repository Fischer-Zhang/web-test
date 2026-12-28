"""Size ranges in the generic grids: no two active rows may cover the same
size, otherwise that size has two defaults and which one applies is luck.

Excel never checks this, and neither do the tables' own unique keys -- they
only stop two *identical* ranges, so (3, 6] and (5, 8] fit side by side. Same
approach as the tolerance page (see services/tolerances.py, and
db/business-rules.md §13.1 for why the check is a locking read made after the
write).

Which columns form a range can't be read from console_fields: order_group
ties 內徑下限/上限 together just the same, and those may overlap freely. So
it's written down here, per table. A grid whose table isn't listed, or whose
configuration lacks one of the columns, simply isn't checked.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, replace
from decimal import Decimal
from itertools import pairwise
from typing import Any

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.features.param_console.services.formatting import plain_number
from app.features.param_console.services.grid_engine.config import GridSpec
from app.features.param_console.services.grid_engine.logic import (
    ACTIVE_COLUMN,
    bind_value,
    compute_record_key,
    db_val,
)


@dataclass(frozen=True)
class RangeRule:
    """`low` < size <= `high`. Only rows with equal `scope` columns compete."""

    low: str
    high: str
    scope: tuple[str, ...] = ()
    # A row may be about one size instead of a range: the lower bound is left
    # blank (that is how the table's own column comment defines it) and
    # `high` is the size. Gaps between such rows are normal.
    single_sizes: bool = False


RANGE_RULES: dict[str, RangeRule] = {
    "anneal_preset_custom": RangeRule(
        "size_min_mm",
        "size_max_mm",
        scope=("customer_product", "model_category", "steel_grade", "anneal_pass_no"),
        single_sizes=True,
    ),
    "preset_bar_form": RangeRule("dia_min_mm", "dia_max_mm"),
    "preset_coil_form": RangeRule("dia_min_mm", "dia_max_mm"),
    "corner_radius": RangeRule("size_gt", "size_le", scope=("shape",)),
}


@dataclass(frozen=True)
class SizeRange:
    low: Decimal | None  # None = the single size `high`
    high: Decimal

    def __str__(self) -> str:
        if self.low is None:
            return plain_number(self.high)
        return f"{plain_number(self.low)}–{plain_number(self.high)}"

    def contains(self, size: Decimal) -> bool:
        return size == self.high if self.low is None else self.low < size <= self.high

    def overlaps(self, other: SizeRange) -> bool:
        if self.low is None:
            return other.contains(self.high)
        if other.low is None:
            return self.contains(other.high)
        return self.low < other.high and other.low < self.high


def rule_for(spec: GridSpec) -> RangeRule | None:
    rule = RANGE_RULES.get(spec.table_name)
    if rule is None:
        return None
    needed = (rule.low, rule.high, ACTIVE_COLUMN, *rule.scope)
    return rule if all(spec.field_named(c) is not None for c in needed) else None


def with_editable_ranges(spec: GridSpec) -> GridSpec:
    """The bounds of a range can be changed on existing rows as well, although
    console_fields has them as NEW (only while adding a row). That setting
    stays as it is: Excel goes by it too, and doesn't check for overlaps."""
    rule = rule_for(spec)
    if rule is None:
        return spec
    bounds = (rule.low, rule.high)
    fields = tuple(
        replace(f, edit_mode="Y") if f.column_name in bounds and f.edit_mode == "NEW" else f
        for f in spec.fields
    )
    return replace(spec, fields=fields)


def range_of(rule: RangeRule, values: Mapping[str, Any]) -> SizeRange | None:
    """None when the row's range isn't complete."""
    low, high = db_val("N", values.get(rule.low)), db_val("N", values.get(rule.high))
    if not isinstance(high, Decimal):
        return None
    if not isinstance(low, Decimal):
        return SizeRange(None, high) if rule.single_sizes else None
    # "16 to 16" is how someone may write a single size too.
    if rule.single_sizes and low == high:
        return SizeRange(None, high)
    return SizeRange(low, high)


@dataclass(frozen=True)
class Overlap:
    mine: SizeRange
    other: SizeRange
    other_key: str


def _scope_params(spec: GridSpec, rule: RangeRule, values: Mapping[str, Any]) -> dict[str, object]:
    params: dict[str, object] = {}
    for column in rule.scope:
        field = spec.field_named(column)
        assert field is not None  # rule_for() checked
        params[column] = bind_value(field, values.get(column))
    return params


def _active_rows(
    db: Session, spec: GridSpec, rule: RangeRule, scope_params: Mapping[str, object], *, lock: bool
) -> list[dict[str, Any]]:
    columns = dict.fromkeys([f.column_name for f in spec.fields if f.is_key] + [rule.low, rule.high])
    where = [f"`{ACTIVE_COLUMN}` = 1", *(f"`{c}` <=> :{c}" for c in rule.scope)]
    sql = (
        f"SELECT {', '.join(f'`{c}`' for c in columns)} FROM `{spec.table_name}` "
        f"WHERE {' AND '.join(where)} ORDER BY `{rule.high}`"
    )
    rows = db.execute(text(sql + (" FOR UPDATE" if lock else "")), dict(scope_params)).mappings()
    return [{str(k): v for k, v in row.items()} for row in rows]


def find_overlaps(db: Session, spec: GridSpec, rule: RangeRule, values: Mapping[str, Any]) -> list[Overlap]:
    """Active rows whose range overlaps that of the (already written, active)
    row `values`."""
    mine = range_of(rule, values)
    if mine is None:
        return []
    my_key = compute_record_key(spec, values)
    overlaps: list[Overlap] = []
    for row in _active_rows(db, spec, rule, _scope_params(spec, rule, values), lock=True):
        other = range_of(rule, row)
        if other is None or not mine.overlaps(other):
            continue
        key = compute_record_key(spec, row)
        if key == my_key and other == mine:
            continue  # the row itself
        overlaps.append(Overlap(mine, other, key))
    return overlaps


def joined_ranges(ranges: Iterable[SizeRange]) -> list[SizeRange]:
    """What they cover together: ranges that follow on from each other as one."""
    joined: list[SizeRange] = []
    for low, high in sorted((r.low, r.high) for r in ranges if r.low is not None):
        if joined and low <= joined[-1].high:
            joined[-1] = SizeRange(joined[-1].low, max(joined[-1].high, high))
        else:
            joined.append(SizeRange(low, high))
    return joined


def find_gaps(ranges: Iterable[SizeRange]) -> list[SizeRange]:
    """The stretches between the lowest and the highest bound that no range
    covers."""
    joined = joined_ranges(ranges)
    return [SizeRange(a.high, b.low) for a, b in pairwise(joined) if b.low is not None]


def describe_gaps(db: Session, spec: GridSpec, rule: RangeRule, values: Mapping[str, Any]) -> list[str]:
    """Sizes that no active row covers, in the scope the row `values` belongs
    to. A hint, never an error: 盤線型體 has had such gaps all along."""
    if rule.single_sizes:
        return []
    params = _scope_params(spec, rule, values)
    ranges = [range_of(rule, row) for row in _active_rows(db, spec, rule, params, lock=False)]
    where = "、".join(str(params[c]) for c in rule.scope)
    return [
        f"{where + '：' if where else ''}尺寸 {gap} 沒有啟用中的設定"
        for gap in find_gaps(r for r in ranges if r is not None)
    ]
