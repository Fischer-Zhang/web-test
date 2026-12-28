from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.session import get_db
from app.features.param_console.schemas.prop_catalog import CatalogItem
from app.features.param_console.services.prop_catalog import list_catalog
from app.models.app_user import AppUser

router = APIRouter(prefix="/prop-catalog", tags=["prop-catalog"])


@router.get("", response_model=list[CatalogItem])
def get_prop_catalog(
    db: Session = Depends(get_db),
    _user: AppUser = Depends(get_current_user),
) -> list[CatalogItem]:
    return list_catalog(db)
