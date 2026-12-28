from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.session import get_db
from app.features.param_console.schemas.overview import OverviewPage
from app.features.param_console.services.overview import search_overview
from app.models.app_user import AppUser

router = APIRouter(prefix="/overview", tags=["overview"])


@router.get("", response_model=OverviewPage)
def overview(
    keyword: str = Query("", max_length=100),
    category: str = Query("", max_length=20),
    include_inactive: bool = False,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db),
    _user: AppUser = Depends(get_current_user),
) -> OverviewPage:
    return search_overview(
        db,
        keyword=keyword,
        category=category,
        include_inactive=include_inactive,
        page=page,
        page_size=page_size,
    )
