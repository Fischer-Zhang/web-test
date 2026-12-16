from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict


class ToleranceValuePayload(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    process_state: str
    tol_minus: float
    tol_plus: float


class ToleranceSegmentListItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    code: str
    shape: str
    shape_param: str
    size_gt: float
    size_le: float
    version: int
    updated_by: str
    updated_at: datetime
    values: list[ToleranceValuePayload]


class ToleranceSegmentSaveItem(BaseModel):
    # None => this is a new segment (insert); otherwise the id of an
    # existing one, and `version` must match what the client last loaded
    # (see app/services/tolerances.py's segment-level lock).
    id: int | None = None
    version: int | None = None
    code: str
    shape: str
    shape_param: str
    size_gt: float
    size_le: float
    values: list[ToleranceValuePayload]


class ToleranceSaveRequest(BaseModel):
    segments: list[ToleranceSegmentSaveItem]


class ToleranceSaveResult(BaseModel):
    inserted: int
    updated: int
