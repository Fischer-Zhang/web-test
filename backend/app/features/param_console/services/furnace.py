"""Furnace grouping, port of VBA HeatTreat.Furnace_Build (db/business-
rules.md §7). Read-only: groups active steel grades' standard annealing
conditions together with active custom annealing presets by how close
their hold times and temperatures are, so items close enough to share one
furnace run get grouped together.

anneal_preset_custom is read with raw SQL rather than an ORM model on
purpose: it's one of the generic grid engine's own tables (grid_code=
anneal_cus), and the project's hybrid-ORM strategy keeps those on Core/
text() rather than adding a parallel ORM mapping for something already
managed dynamically elsewhere (see the plan's "混合式 ORM 策略").
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.features.param_console.models import SteelAnnealing, SteelGrade


@dataclass
class FurnaceItem:
    source: str
    label: str
    temp: Decimal
    hours: Decimal


class TooManyGroupsError(Exception):
    def __init__(self, count: int, max_groups: int) -> None:
        super().__init__(f"{count} groups > max {max_groups}")
        self.count = count
        self.max_groups = max_groups


def _collect_items(db: Session) -> list[FurnaceItem]:
    items: list[FurnaceItem] = []

    standard_stmt = (
        select(SteelGrade.name, SteelAnnealing.hold_temp, SteelAnnealing.hold_hours)
        .join(SteelAnnealing, SteelAnnealing.grade_id == SteelGrade.id)
        .where(SteelGrade.status == "使用中", SteelAnnealing.hold_hours.is_not(None))
    )
    for name, hold_temp, hold_hours in db.execute(standard_stmt):
        items.append(
            FurnaceItem(source="標準", label=name, temp=Decimal(hold_temp), hours=Decimal(hold_hours))
        )

    custom_rows = db.execute(
        text(
            "SELECT customer_product, model_category, steel_grade, anneal_pass_no, soak_temp, soak_hours "
            "FROM anneal_preset_custom WHERE is_active = 1"
        )
    ).mappings()
    for row in custom_rows:
        label = (
            f"{row['customer_product']}-{row['model_category']}-{row['steel_grade']}"
            f"（第{row['anneal_pass_no']}次退）"
        )
        items.append(
            FurnaceItem(
                source="客製",
                label=label,
                temp=Decimal(str(row["soak_temp"])),
                hours=Decimal(str(row["soak_hours"])),
            )
        )

    return items


def _cluster(items: list[FurnaceItem], key: str, tolerance: Decimal) -> list[list[FurnaceItem]]:
    """Greedy clustering shared by both grouping passes: sort ascending by
    `key`, start a new group whenever the running item is further than
    `tolerance` from the CURRENT group's minimum (its first/smallest member,
    since the input is sorted) -- not from the previous item.
    """
    ordered = sorted(items, key=lambda i: getattr(i, key))
    groups: list[list[FurnaceItem]] = []
    for item in ordered:
        value = getattr(item, key)
        if groups and value - getattr(groups[-1][0], key) <= tolerance:
            groups[-1].append(item)
        else:
            groups.append([item])
    return groups


def build_furnace_groups(
    db: Session,
    *,
    hour_tolerance: Decimal,
    temp_tolerance: Decimal,
    max_groups: int | None = None,
) -> list[list[FurnaceItem]]:
    items = _collect_items(db)
    if not items:
        return []

    final_groups: list[list[FurnaceItem]] = []
    for hour_group in _cluster(items, "hours", hour_tolerance):
        final_groups.extend(_cluster(hour_group, "temp", temp_tolerance))

    if max_groups is not None and len(final_groups) > max_groups:
        raise TooManyGroupsError(len(final_groups), max_groups)

    # Rule 3: sort groups by (lowest temp, shortest hours).
    final_groups.sort(key=lambda g: (min(i.temp for i in g), min(i.hours for i in g)))
    return final_groups
