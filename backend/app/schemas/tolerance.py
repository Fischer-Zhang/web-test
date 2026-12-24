from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, FiniteFloat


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


class ToleranceValueInput(BaseModel):
    # May be blank here so that the service can say which one is.
    process_state: str
    tol_minus: FiniteFloat | None = None
    tol_plus: FiniteFloat | None = None


class ToleranceSegmentSaveItem(BaseModel):
    # None => this is a new segment (insert); otherwise the id of an
    # existing one, and `version` must match what the client last loaded
    # (see app/services/tolerances.py's segment-level lock).
    id: int | None = None
    version: int | None = None
    code: str
    shape: str
    shape_param: str
    size_gt: FiniteFloat | None = None
    size_le: FiniteFloat | None = None
    values: list[ToleranceValueInput]


class ToleranceSegmentDelete(BaseModel):
    id: int
    # Must match what the client last loaded, like for an edit: nobody
    # should delete values they haven't seen.
    version: int
    # Only to name the segment if it turns out to be gone already.
    code: str = ""


class ToleranceSaveRequest(BaseModel):
    segments: list[ToleranceSegmentSaveItem] = []
    deleted: list[ToleranceSegmentDelete] = []


class ToleranceSaveResult(BaseModel):
    inserted: int
    updated: int
    deleted: int
