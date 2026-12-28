from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.session import get_db
from app.features.param_console.schemas.anneal_report import AnnealReportResponse
from app.features.param_console.services.anneal_report import build_anneal_report
from app.models.app_user import AppUser

router = APIRouter(prefix="/anneal-report", tags=["anneal-report"])


@router.get("", response_model=AnnealReportResponse)
def get_anneal_report(
    db: Session = Depends(get_db),
    _user: AppUser = Depends(get_current_user),
) -> AnnealReportResponse:
    standard, custom = build_anneal_report(db)
    return AnnealReportResponse(standard=standard, custom=custom)
