from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.session import get_db
from app.features.param_console.schemas.dashboard import DashboardStats
from app.features.param_console.services.dashboard import get_dashboard_stats
from app.models.app_user import AppUser

router = APIRouter(prefix="/dashboard", tags=["dashboard"])


@router.get("", response_model=DashboardStats)
def dashboard(
    db: Session = Depends(get_db),
    _user: AppUser = Depends(get_current_user),
) -> DashboardStats:
    return get_dashboard_stats(db)
