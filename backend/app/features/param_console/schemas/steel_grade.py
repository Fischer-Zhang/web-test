from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, FiniteFloat


class CompositionPayload(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    element: str
    min_pct: FiniteFloat | None = None
    max_pct: FiniteFloat | None = None
    # Canonical display text ("0.06-0.08", "≤0.030", "≥0.20"). The frontend
    # owns deciding whether a row was actually touched this edit: an
    # untouched element is echoed back exactly as loaded (see
    # db/business-rules.md §8 -- "沒改過的元素保留原始文字寫法"), a touched
    # one is re-derived from min/max before being sent here. The backend
    # trusts and stores whatever is sent, after validating the numbers.
    raw_text: str | None = None


class AnnealingPayload(BaseModel):
    """As typed. Everything may be missing or fractional here on purpose: the
    service then answers "保溫溫度 不可空白", where a stricter type would
    only make Pydantic answer in terms the page can't show."""

    ac1_temp: FiniteFloat | None = None
    anneal_type: str | None = None
    hold_temp: FiniteFloat | None = None
    hold_hours: FiniteFloat | None = None
    heat_rate: FiniteFloat | None = None
    cool_rate: FiniteFloat | None = None
    cool_to_temp: FiniteFloat | None = None
    heat_treat_hardness_min: FiniteFloat | None = None
    heat_treat_hardness_max: FiniteFloat | None = None
    heat_treat_hardness_unit: str | None = None
    forming_hardness_min: FiniteFloat | None = None
    forming_hardness_max: FiniteFloat | None = None
    forming_hardness_unit: str | None = None


class Hardness(BaseModel):
    """The two ranges of a grade, each in a unit of its own (db/business-rules.md §6.1)."""

    model_config = ConfigDict(from_attributes=True)

    heat_treat_hardness_min: float | None
    heat_treat_hardness_max: float | None
    heat_treat_hardness_unit: str | None
    forming_hardness_min: float | None
    forming_hardness_max: float | None
    forming_hardness_unit: str | None


class AnnealingDetail(Hardness):
    ac1_temp: int | None
    anneal_type: str | None
    hold_temp: int
    hold_hours: float | None
    heat_rate: int
    cool_rate: int
    cool_to_temp: int
    # STORED GENERATED in the database (db/business-rules.md §6) -- read-only,
    # never part of a save request.
    heat_hours: float | None
    cool_hours: float | None
    heat_treat_hardness_center: float | None


class SteelGradeListItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    code: str | None
    standard: str
    category: str
    subcategory: str | None
    name: str
    short_name: str | None
    status: str
    # What the list shows of it: to compare all grades without opening each one.
    annealing: Hardness | None
    updated_by: str
    updated_at: datetime


class SteelGradeDetail(SteelGradeListItem):
    other_elements: str | None
    characteristics: str | None
    remarks: str | None
    created_by: str
    created_at: datetime
    version: int
    compositions: list[CompositionPayload]
    annealing: AnnealingDetail | None


class SteelGradeSaveRequest(BaseModel):
    code: str | None = None
    standard: str
    category: str
    subcategory: str | None = None
    name: str
    short_name: str | None = None
    other_elements: str | None = None
    characteristics: str | None = None
    remarks: str | None = None
    status: str = "使用中"
    # Required on update (the client's believed current version, for the
    # optimistic-lock check); ignored on create.
    version: int | None = None
    compositions: list[CompositionPayload] = []
    annealing: AnnealingPayload | None = None


class SteelGradeSaveResult(BaseModel):
    id: int
    version: int
