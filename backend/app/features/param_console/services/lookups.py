"""Dropdown value lists, port of VBA ConsoleCore.LoadLists
(db/business-rules.md §2): three are live DISTINCT queries against the
database, two are static lists maintained in this file rather than queried.
The last three are for 預設值查詢: what it can be asked about.
"""

from __future__ import annotations

from collections.abc import Iterable

from sqlalchemy import distinct, select, text
from sqlalchemy.orm import Session

from app.features.param_console.models import SteelAnnealing, SteelGrade, ToleranceSegment

STATUS_VALUES = ["使用中", "停用"]
# Order matches the original "清單" worksheet's E column, not alphabetical.
ELEMENT_VALUES = [
    "C", "Si", "Mn", "P", "S", "Cr", "Mo", "Ni", "V",
    "B", "Pb", "Cu", "W", "Nb", "Ti", "Al", "Co", "N",
]  # fmt: skip
# Not from LoadLists -- a fixed, small set tied to the tolerance page's own
# business logic (db/business-rules.md §9/§13), in the same order
# v_param_overview's FIELD() sorts them.
PROCESS_STATE_VALUES = ["冷抽中間品", "輕冷抽中間品", "冷抽最終品"]
# Nor these: what a grade's hardness may be measured in (§6.1).
HARDNESS_UNIT_VALUES = ["HRB", "HRC"]


class LookupNotFoundError(Exception):
    def __init__(self, name: str) -> None:
        super().__init__(name)
        self.name = name


def _in_use(db: Session, table: str, column: str) -> list[str]:
    sql = f"SELECT DISTINCT {column} FROM {table} WHERE is_active = 1 ORDER BY {column}"
    return [v for v in db.scalars(text(sql)) if v]


def _together(first: Iterable[str], second: Iterable[str]) -> list[str]:
    """Not a UNION: the tables were not all created with the same collation,
    and MySQL refuses to compare their texts."""
    return list(dict.fromkeys([*first, *second]))


def list_lookup(db: Session, name: str) -> list[str]:
    if name == "standards":
        return [
            v for v in db.scalars(select(distinct(SteelGrade.standard)).order_by(SteelGrade.standard)) if v
        ]
    if name == "categories":
        return [
            v for v in db.scalars(select(distinct(SteelGrade.category)).order_by(SteelGrade.category)) if v
        ]
    if name == "anneal-types":
        rows = db.scalars(
            select(distinct(SteelAnnealing.anneal_type))
            .where(SteelAnnealing.anneal_type.is_not(None))
            .order_by(SteelAnnealing.anneal_type)
        )
        return [v for v in rows if v]
    if name == "shapes":
        shapes = db.scalars(select(distinct(ToleranceSegment.shape)).order_by(ToleranceSegment.shape))
        return _together(shapes, _in_use(db, "corner_radius", "shape"))
    if name == "steel-names":
        names = db.scalars(select(SteelGrade.name).order_by(SteelGrade.name))
        return _together(names, _in_use(db, "anneal_preset_custom", "steel_grade"))
    if name == "customers":
        return _in_use(db, "anneal_preset_custom", "customer_product")
    if name == "statuses":
        return STATUS_VALUES
    if name == "elements":
        return ELEMENT_VALUES
    if name == "hardness-units":
        return HARDNESS_UNIT_VALUES
    if name == "process-states":
        return PROCESS_STATE_VALUES
    raise LookupNotFoundError(name)
