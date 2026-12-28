from __future__ import annotations

from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.session import get_db
from app.features.param_console.schemas.furnace import FurnaceGroup, FurnaceGroupItem, FurnaceGroupResponse
from app.features.param_console.services.furnace import TooManyGroupsError, build_furnace_groups
from app.models.app_user import AppUser

router = APIRouter(prefix="/furnace-groups", tags=["furnace"])


@router.get("", response_model=FurnaceGroupResponse)
def get_furnace_groups(
    hour_tolerance: float = Query(0, ge=0),
    temp_tolerance: float = Query(20, ge=0),
    max_groups: int | None = Query(None, ge=1),
    db: Session = Depends(get_db),
    _user: AppUser = Depends(get_current_user),
) -> FurnaceGroupResponse:
    try:
        groups = build_furnace_groups(
            db,
            hour_tolerance=Decimal(str(hour_tolerance)),
            temp_tolerance=Decimal(str(temp_tolerance)),
            max_groups=max_groups,
        )
    except TooManyGroupsError as exc:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            f"分組數（{exc.count}）超過上限（{exc.max_groups}），請放寬時數或溫度容許範圍",
        ) from exc

    return FurnaceGroupResponse(
        hour_tolerance=hour_tolerance,
        temp_tolerance=temp_tolerance,
        groups=[
            FurnaceGroup(
                temp_min=float(min(i.temp for i in g)),
                temp_max=float(max(i.temp for i in g)),
                hours_min=float(min(i.hours for i in g)),
                hours_max=float(max(i.hours for i in g)),
                count=len(g),
                items=[
                    FurnaceGroupItem(source=i.source, label=i.label, temp=float(i.temp), hours=float(i.hours))
                    for i in g
                ],
            )
            for g in groups
        ],
    )
