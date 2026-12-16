from __future__ import annotations

from pydantic import BaseModel


class FurnaceGroupItem(BaseModel):
    source: str  # "標準" or "客製"
    label: str
    temp: float
    hours: float


class FurnaceGroup(BaseModel):
    temp_min: float
    temp_max: float
    hours_min: float
    hours_max: float
    count: int
    items: list[FurnaceGroupItem]


class FurnaceGroupResponse(BaseModel):
    hour_tolerance: float
    temp_tolerance: float
    groups: list[FurnaceGroup]
