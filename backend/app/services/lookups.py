"""Dropdown value lists, port of VBA ConsoleCore.LoadLists
(db/business-rules.md §2): three are live DISTINCT queries against the
database, two are static lists maintained in this file rather than queried.
"""

from __future__ import annotations

from sqlalchemy import distinct, select
from sqlalchemy.orm import Session

from app.models.legacy import SteelAnnealing, SteelGrade

STATUS_VALUES = ["使用中", "停用"]
# Order matches the original "清單" worksheet's E column, not alphabetical.
ELEMENT_VALUES = [
    "C", "Si", "Mn", "P", "S", "Cr", "Mo", "Ni", "V",
    "B", "Pb", "Cu", "W", "Nb", "Ti", "Al", "Co", "N",
]  # fmt: skip


class LookupNotFoundError(Exception):
    def __init__(self, name: str) -> None:
        super().__init__(name)
        self.name = name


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
    if name == "statuses":
        return STATUS_VALUES
    if name == "elements":
        return ELEMENT_VALUES
    raise LookupNotFoundError(name)
