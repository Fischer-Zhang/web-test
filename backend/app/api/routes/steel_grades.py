from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_role
from app.db.session import get_db
from app.models.app_user import AppUser, UserRole
from app.schemas.steel_grade import (
    SteelGradeDetail,
    SteelGradeListItem,
    SteelGradeSaveRequest,
    SteelGradeSaveResult,
)
from app.services import steel_grades as service
from app.services.steel_grades import (
    SteelGradeConflictError,
    SteelGradeNotFoundError,
    SteelGradeValidationError,
)

router = APIRouter(prefix="/api/steel-grades", tags=["steel-grades"])


@router.get("", response_model=list[SteelGradeListItem])
def list_steel_grades(
    keyword: str | None = None,
    status_filter: str | None = None,
    db: Session = Depends(get_db),
    _user: AppUser = Depends(get_current_user),
) -> list[SteelGradeListItem]:
    grades = service.list_steel_grades(db, keyword=keyword, status=status_filter)
    return [SteelGradeListItem.model_validate(g) for g in grades]


@router.get("/{grade_id}", response_model=SteelGradeDetail)
def get_steel_grade(
    grade_id: int,
    db: Session = Depends(get_db),
    _user: AppUser = Depends(get_current_user),
) -> SteelGradeDetail:
    try:
        grade = service.get_steel_grade(db, grade_id)
    except SteelGradeNotFoundError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "找不到這個鋼種") from None
    return SteelGradeDetail.model_validate(grade)


@router.post("", response_model=SteelGradeSaveResult, status_code=status.HTTP_201_CREATED)
def create_steel_grade(
    body: SteelGradeSaveRequest,
    db: Session = Depends(get_db),
    user: AppUser = Depends(require_role(UserRole.editor, UserRole.admin)),
) -> SteelGradeSaveResult:
    try:
        grade = service.create_steel_grade(db, body, acting_user=user.display_name)
    except SteelGradeValidationError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail={"errors": exc.errors}) from exc
    except SteelGradeConflictError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, detail={"message": exc.message}) from exc
    return SteelGradeSaveResult(id=grade.id, version=grade.version)


@router.put("/{grade_id}", response_model=SteelGradeSaveResult)
def update_steel_grade(
    grade_id: int,
    body: SteelGradeSaveRequest,
    db: Session = Depends(get_db),
    user: AppUser = Depends(require_role(UserRole.editor, UserRole.admin)),
) -> SteelGradeSaveResult:
    try:
        grade = service.update_steel_grade(db, grade_id, body, acting_user=user.display_name)
    except SteelGradeNotFoundError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "找不到這個鋼種") from None
    except SteelGradeValidationError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail={"errors": exc.errors}) from exc
    except SteelGradeConflictError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, detail={"message": exc.message}) from exc
    return SteelGradeSaveResult(id=grade.id, version=grade.version)
