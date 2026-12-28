from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict

from app.features.param_console.schemas.steel_grade import AnnealingDetail
from app.features.param_console.schemas.tolerance import ToleranceSegmentListItem


class ResolvedTolerance(BaseModel):
    """One group of segments, i.e. one dimension of one shape."""

    shape: str
    shape_param: str
    # The one it was looked up by.
    size: float
    # None: no segment of the group covers the size.
    segment: ToleranceSegmentListItem | None
    # The sizes the group does cover, e.g. ["0–80"].
    covers: list[str]


class ResolvedGrade(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    standard: str
    category: str
    status: str
    annealing: AnnealingDetail | None


class ResolvedField(BaseModel):
    column_name: str
    label: str


class ResolvedGap(BaseModel):
    """Rows that go together, none of which applies."""

    # What they have in common, e.g. the shape; "" when the whole table is one
    # group.
    group: str
    # The sizes they do cover. Empty for a table of single sizes.
    covers: list[str]
    # How many would apply if they weren't switched off.
    inactive: int


class ResolvedTable(BaseModel):
    """What one of the generic grids has to say."""

    grid_code: str
    title: str
    fields: list[ResolvedField]
    # Active rows that apply, as GET /grids/{code} has them.
    rows: list[dict[str, Any]]
    gaps: list[ResolvedGap]


class Resolution(BaseModel):
    """Only what was asked about: no size, no tolerances."""

    tolerances: list[ResolvedTolerance]
    grades: list[ResolvedGrade]
    tables: list[ResolvedTable]
