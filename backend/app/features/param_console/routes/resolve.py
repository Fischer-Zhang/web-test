from __future__ import annotations

from decimal import Decimal
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.session import get_db
from app.features.param_console.schemas.resolve import Resolution
from app.features.param_console.services.resolve import Question, dimensions, resolve
from app.models.app_user import AppUser

router = APIRouter(prefix="/resolve", tags=["resolve"])

Size = Annotated[Decimal | None, Query(gt=0, le=100_000)]


@router.get("/dimensions", response_model=dict[str, list[str]])
def get_dimensions(
    db: Session = Depends(get_db),
    _user: AppUser = Depends(get_current_user),
) -> dict[str, list[str]]:
    return dimensions(db)


@router.get("", response_model=Resolution)
def resolve_defaults(
    size: Size = None,
    width: Size = None,
    height: Size = None,
    diagonal: Size = None,
    shape: Annotated[str, Query(max_length=20)] = "",
    steel_grade: Annotated[str, Query(max_length=64)] = "",
    customer: Annotated[str, Query(max_length=100)] = "",
    pass_no: Annotated[int | None, Query(ge=1, le=100)] = None,
    db: Session = Depends(get_db),
    _user: AppUser = Depends(get_current_user),
) -> Resolution:
    question = Question(
        size=size,
        width=width,
        height=height,
        diagonal=diagonal,
        shape=shape.strip(),
        steel_grade=steel_grade.strip(),
        customer=customer.strip(),
        pass_no=pass_no,
    )
    return resolve(db, question)
