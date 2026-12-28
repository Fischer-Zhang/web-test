from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.session import get_db
from app.features.param_console.services.lookups import LookupNotFoundError, list_lookup
from app.models.app_user import AppUser

router = APIRouter(prefix="/lookups", tags=["lookups"])


@router.get("/{name}", response_model=list[str])
def get_lookup(
    name: str,
    db: Session = Depends(get_db),
    _user: AppUser = Depends(get_current_user),
) -> list[str]:
    try:
        return list_lookup(db, name)
    except LookupNotFoundError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"找不到清單：{name}") from None
