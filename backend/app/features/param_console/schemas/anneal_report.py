from __future__ import annotations

from pydantic import BaseModel


class StandardAnnealRow(BaseModel):
    grade_id: int
    grade_name: str
    standard: str
    category: str
    # As the steel grade has it, e.g. "0.43-0.48"; None when it isn't filled in.
    carbon: str | None
    anneal_type: str | None
    hold_temp: int
    hold_hours: float | None
    heat_rate: int
    heat_hours: float | None
    cool_rate: int
    cool_to_temp: int
    cool_hours: float | None
    heat_treat_hardness_min: float | None
    heat_treat_hardness_max: float | None
    heat_treat_hardness_center: float | None
    heat_treat_hardness_unit: str | None
    forming_hardness_min: float | None
    forming_hardness_max: float | None
    forming_hardness_unit: str | None


class CustomAnnealRow(BaseModel):
    # How the page 退火客製 knows this row; None when that page is switched off.
    record_key: str | None
    customer_product: str
    model_category: str
    steel_grade: str
    size_min_mm: float | None
    size_max_mm: float
    anneal_pass_no: int
    soak_temp: float
    soak_hours: float
    hardness_min: float
    hardness_max: float
    hardness_target: float | None


class AnnealReportResponse(BaseModel):
    standard: list[StandardAnnealRow]
    custom: list[CustomAnnealRow]
