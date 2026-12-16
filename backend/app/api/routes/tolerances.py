from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_role
from app.db.session import get_db
from app.models.app_user import AppUser, UserRole
from app.schemas.tolerance import ToleranceSaveRequest, ToleranceSaveResult, ToleranceSegmentListItem
from app.services import tolerances as service
from app.services.tolerances import ToleranceConflictError, ToleranceValidationError

router = APIRouter(prefix="/api/tolerances", tags=["tolerances"])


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
    try:
        result = service.save_tolerances(db, body.segments, acting_user=user.display_name)
    except ToleranceValidationError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail={"errors": exc.errors}) from exc
    except ToleranceConflictError as exc:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            detail={"conflicts": exc.conflicts, "duplicates": exc.duplicates},
        ) from exc
    return ToleranceSaveResult(**result)
