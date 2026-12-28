"""預設值查詢: the defaults that apply to one size, shape, steel grade and
customer. Until now that meant reading through the ranges of each table.

Nothing here is a rule of its own. A row applies when it is active and its
range covers the size, in the same sense as when it is saved: low < size <=
high (see grid_engine/ranges.py). That no row applies is an answer too, and
the one that whoever looks after the defaults wants to know about.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from sqlalchemy import or_, select
from sqlalchemy.orm import Session, selectinload

from app.features.param_console.models import SteelGrade, ToleranceSegment
from app.features.param_console.schemas.resolve import (
    Resolution,
    ResolvedField,
    ResolvedGap,
    ResolvedGrade,
    ResolvedTable,
    ResolvedTolerance,
)
from app.features.param_console.schemas.tolerance import ToleranceSegmentListItem
from app.features.param_console.services.grid_engine.config import GridSpec
from app.features.param_console.services.grid_engine.logic import cell_text, is_active
from app.features.param_console.services.grid_engine.ranges import (
    RANGE_RULES,
    RangeRule,
    SizeRange,
    joined_ranges,
    range_of,
    rule_for,
)
from app.features.param_console.services.grid_engine.service import list_grids, list_rows
from app.features.param_console.services.tolerances import list_tolerance_segments

# About the row, not about the default.
_NOT_SHOWN = ("updated_by", "updated_at")
# What stands between several names in one 材質. No dash: grades have them.
_BETWEEN_NAMES = re.compile(r"[\s/／、,，;；+＋&]+")


@dataclass(frozen=True)
class Question:
    """Whatever is left blank doesn't narrow the answer down."""

    size: Decimal | None = None
    # Of a shape that has more than one dimension; see _size_for().
    width: Decimal | None = None
    height: Decimal | None = None
    diagonal: Decimal | None = None
    shape: str = ""
    steel_grade: str = ""
    # Part of 客戶-產品 will do.
    customer: str = ""
    pass_no: int | None = None


def _size_for(shape_param: str, question: Question) -> Decimal | None:
    """The size to look a 形狀參數 up by. 寬, 高 and 對角 each have their own;
    everything else (直徑, 對邊) goes by the plain size. Without a shape there
    is only one size, which then stands for whatever each row measures."""
    own = {"寬": question.width, "高": question.height, "對角": question.diagonal}
    if shape_param not in own or (question.shape == "" and own[shape_param] is None):
        return question.size
    return own[shape_param]


def dimensions(db: Session) -> dict[str, list[str]]:
    """What is measured on each shape: {"長方形類": ["寬", "高", "對角"]}."""
    found: dict[str, list[str]] = {}
    for segment in list_tolerance_segments(db):
        params = found.setdefault(segment.shape, [])
        if segment.shape_param not in params:
            params.append(segment.shape_param)
    return found


def resolve(db: Session, question: Question) -> Resolution:
    grades = _find_grades(db, question.steel_grade)
    return Resolution(
        tolerances=_tolerances(db, question),
        grades=[ResolvedGrade.model_validate(g) for g in grades],
        tables=_tables(db, question, _names_of(question.steel_grade, grades)),
    )


def _covers(ranges: Iterable[SizeRange]) -> list[str]:
    return [str(r) for r in joined_ranges(ranges)]


def _tolerances(db: Session, question: Question) -> list[ResolvedTolerance]:
    groups: dict[tuple[str, str], list[ToleranceSegment]] = {}
    for segment in list_tolerance_segments(db):
        if question.shape in ("", segment.shape):
            groups.setdefault((segment.shape, segment.shape_param), []).append(segment)

    answer = []
    for (shape, shape_param), segments in groups.items():
        size = _size_for(shape_param, question)
        if size is None:
            continue
        found = next((s for s in segments if SizeRange(s.size_gt, s.size_le).contains(size)), None)
        answer.append(
            ResolvedTolerance(
                shape=shape,
                shape_param=shape_param,
                size=float(size),
                segment=ToleranceSegmentListItem.model_validate(found) if found else None,
                covers=_covers(SizeRange(s.size_gt, s.size_le) for s in segments),
            )
        )
    return answer


def _find_grades(db: Session, typed: str) -> list[SteelGrade]:
    if not typed:
        return []
    stmt = (
        select(SteelGrade)
        .options(selectinload(SteelGrade.annealing))
        .where(or_(SteelGrade.name == typed, SteelGrade.short_name == typed, SteelGrade.code == typed))
        .order_by(SteelGrade.name)
    )
    return list(db.scalars(stmt).all())


def _names_of(typed: str, grades: list[SteelGrade]) -> set[str]:
    """The tables have 材質 as free text, which may be any of a grade's names."""
    names = {typed, *(n for g in grades for n in (g.name, g.short_name, g.code) if n)}
    return {n.casefold() for n in names if n}


def _names_in(value: str) -> set[str]:
    """That text as a whole, and each name in it: one row may be about several
    grades (so says the comment on the column in the database)."""
    return {value.casefold(), *_BETWEEN_NAMES.split(value.casefold())}


def _tables(db: Session, question: Question, grade_names: set[str]) -> list[ResolvedTable]:
    answer = []
    for grid in list_grids(db):
        rule = RANGE_RULES.get(grid["table_name"])
        if rule is None or not _is_asked_about(rule, question):
            continue
        spec, rows = list_rows(db, grid["grid_code"])
        if rule_for(spec) is not None:
            answer.append(_table(spec, rule, rows, question, grade_names))
    return answer


def _table_size(rule: RangeRule, question: Question) -> Decimal | None:
    """R角 goes by 對邊, or by 高 for a shape that has one (標準公差表). The
    other tables have a single 線徑 or 尺寸, which no 寬 or 高 stands in for."""
    if "shape" in rule.scope and question.size is None:
        return question.height
    return question.size


def _is_asked_about(rule: RangeRule, question: Question) -> bool:
    # What was agreed with customers says nothing about a size as such.
    if "customer_product" in rule.scope:
        return bool(question.steel_grade or question.customer)
    return _table_size(rule, question) is not None


def _table(
    spec: GridSpec, rule: RangeRule, rows: list[dict[str, Any]], question: Question, grade_names: set[str]
) -> ResolvedTable:
    # Ranges only add up within a group; single sizes don't add up to anything.
    grouped_by = () if rule.single_sizes else rule.scope
    groups: dict[str, list[dict[str, Any]]] = {}
    for row in rows:
        if _is_possible(row, question, grade_names):
            groups.setdefault("／".join(cell_text(row[c]) for c in grouped_by), []).append(row)

    found: list[dict[str, Any]] = []
    gaps: list[ResolvedGap] = []
    size = _table_size(rule, question)
    for group, members in groups.items():
        applying = [r for r in members if _covers_size(range_of(rule, r), size)]
        active = [r for r in applying if is_active(r)]
        found += active
        if not active:
            ranges = [range_of(rule, r) for r in members if is_active(r)]
            covers = _covers(r for r in ranges if r is not None)
            gaps.append(ResolvedGap(group=group, covers=covers, inactive=len(applying)))
    return ResolvedTable(
        grid_code=spec.grid_code,
        title=spec.title,
        fields=[
            ResolvedField(column_name=f.column_name, label=f.label)
            for f in spec.fields
            if f.data_type != "A" and f.column_name not in _NOT_SHOWN
        ],
        rows=found,
        gaps=gaps,
    )


def _is_possible(row: dict[str, Any], question: Question, grade_names: set[str]) -> bool:
    """Going by everything but the size."""
    tests: dict[str, Callable[[str], bool]] = {}
    if question.shape:
        tests["shape"] = lambda value: value == question.shape
    if grade_names:
        tests["steel_grade"] = lambda value: not grade_names.isdisjoint(_names_in(value))
    if question.customer:
        tests["customer_product"] = lambda value: question.customer.casefold() in value.casefold()
    if question.pass_no is not None:
        tests["anneal_pass_no"] = lambda value: value == str(question.pass_no)
    return all(test(cell_text(row[column])) for column, test in tests.items() if column in row)


def _covers_size(covered: SizeRange | None, size: Decimal | None) -> bool:
    return size is None or (covered is not None and covered.contains(size))
