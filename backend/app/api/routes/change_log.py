from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models.app_user import AppUser
from app.schemas.change_log import ChangeLogPage
from app.services.change_log import list_change_log

router = APIRouter(prefix="/api/change-log", tags=["change-log"])


@router.get("", response_model=ChangeLogPage)
def change_log(
    table_name: str | None = Query(None, max_length=64),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db),
    _user: AppUser = Depends(get_current_user),
) -> ChangeLogPage:
    return list_change_log(db, table_name=table_name, page=page, page_size=page_size)
