from __future__ import annotations

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.session import get_db
from app.features.param_console.schemas.change_log import ChangeLogPage
from app.features.param_console.services.change_log import ChangeLogFilter, list_change_log
from app.models.app_user import AppUser

router = APIRouter(prefix="/change-log", tags=["change-log"])


@router.get("", response_model=ChangeLogPage)
def change_log(
    # May be given several times: a steel grade is spread over three tables.
    table_name: Annotated[list[str] | None, Query()] = None,
    record_key: Annotated[str, Query(max_length=255)] = "",
    action: Annotated[str, Query(max_length=10)] = "",
    changed_by: Annotated[str, Query(max_length=50)] = "",
    date_from: date | None = None,
    date_to: date | None = None,
    keyword: Annotated[str, Query(max_length=100)] = "",
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=200)] = 50,
    db: Session = Depends(get_db),
    _user: AppUser = Depends(get_current_user),
) -> ChangeLogPage:
    wanted = ChangeLogFilter(
        tables=table_name or (),
        record_key=record_key.strip(),
        action=action,
        changed_by=changed_by.strip(),
        date_from=date_from,
        date_to=date_to,
        keyword=keyword,
    )
    return list_change_log(db, wanted, page=page, page_size=page_size)
