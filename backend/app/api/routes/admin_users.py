from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.deps import require_role
from app.db.session import get_db
from app.models.app_user import AppUser, UserRole
from app.schemas.admin_user import AdminUserCreateRequest, AdminUserListItem, AdminUserUpdateRequest
from app.services import admin_users as service
from app.services.admin_users import AdminUserConflictError, AdminUserNotFoundError, AdminUserValidationError

router = APIRouter(prefix="/api/admin/users", tags=["admin-users"])


@router.get("", response_model=list[AdminUserListItem])
def list_users(
    db: Session = Depends(get_db),
    _user: AppUser = Depends(require_role(UserRole.admin)),
) -> list[AdminUserListItem]:
    return [AdminUserListItem.model_validate(u) for u in service.list_users(db)]


@router.post("", response_model=AdminUserListItem, status_code=status.HTTP_201_CREATED)
def create_user(
    body: AdminUserCreateRequest,
    db: Session = Depends(get_db),
    _user: AppUser = Depends(require_role(UserRole.admin)),
) -> AdminUserListItem:
    try:
        user = service.create_user(db, body)
    except AdminUserValidationError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail={"errors": exc.errors}) from exc
    except AdminUserConflictError as exc:
        # In the same words as the other pages' saves (app/api/errors.py): a
        # bare 409 means "changed by someone else, load it again".
        detail = {"reason": "duplicate", "message": exc.message}
        raise HTTPException(status.HTTP_409_CONFLICT, detail) from exc
    return AdminUserListItem.model_validate(user)


@router.put("/{user_id}", response_model=AdminUserListItem)
def update_user(
    user_id: int,
    body: AdminUserUpdateRequest,
    db: Session = Depends(get_db),
    user: AppUser = Depends(require_role(UserRole.admin)),
) -> AdminUserListItem:
    try:
        updated = service.update_user(db, user_id, body, acting_user_id=user.id)
    except AdminUserNotFoundError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "找不到這個帳號") from None
    except AdminUserValidationError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail={"errors": exc.errors}) from exc
    return AdminUserListItem.model_validate(updated)


@router.post("/{user_id}/revoke-sessions", status_code=status.HTTP_204_NO_CONTENT)
def revoke_sessions(
    user_id: int,
    db: Session = Depends(get_db),
    user: AppUser = Depends(require_role(UserRole.admin)),
) -> None:
    if user_id == user.id:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "不能強制登出自己")
    target = db.get(AppUser, user_id)
    if target is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "找不到這個帳號")
    service.revoke_sessions(db, target)
    db.commit()
