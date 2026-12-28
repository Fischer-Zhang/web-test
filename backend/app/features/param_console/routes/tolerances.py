from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_role
from app.db.session import get_db
from app.features.param_console.schemas.tolerance import (
    ToleranceSaveRequest,
    ToleranceSaveResult,
    ToleranceSegmentListItem,
)
from app.features.param_console.services import tolerances as service
from app.models.app_user import AppUser, UserRole

router = APIRouter(prefix="/tolerances", tags=["tolerances"])


@router.get("", response_model=list[ToleranceSegmentListItem])
def list_tolerances(
    db: Session = Depends(get_db),
    _user: AppUser = Depends(get_current_user),
) -> list[ToleranceSegmentListItem]:
    segments = service.list_tolerance_segments(db)
    return [ToleranceSegmentListItem.model_validate(s) for s in segments]


@router.put("", response_model=ToleranceSaveResult)
def save_tolerances(
    body: ToleranceSaveRequest,
    db: Session = Depends(get_db),
    user: AppUser = Depends(require_role(UserRole.editor, UserRole.admin)),
) -> ToleranceSaveResult:
    result = service.save_tolerances(db, body.segments, body.deleted, acting_user=user.display_name)
    return ToleranceSaveResult(**result)
