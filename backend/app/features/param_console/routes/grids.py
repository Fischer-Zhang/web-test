from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_role
from app.db.session import get_db
from app.features.param_console.schemas.grid import (
    GridFieldSchema,
    GridListItem,
    GridRange,
    GridRowsResponse,
    GridSaveRequest,
    GridSaveResult,
    GridSchemaResponse,
)
from app.features.param_console.services.grid_engine import service as grid_service
from app.features.param_console.services.grid_engine.ranges import rule_for
from app.models.app_user import AppUser, UserRole

router = APIRouter(prefix="/grids", tags=["grids"])


@router.get("", response_model=list[GridListItem])
def get_grid_list(
    db: Session = Depends(get_db),
    _user: AppUser = Depends(get_current_user),
) -> list[GridListItem]:
    return [GridListItem(**row) for row in grid_service.list_grids(db)]


@router.get("/{grid_code}/schema", response_model=GridSchemaResponse)
def get_grid_schema(
    grid_code: str,
    db: Session = Depends(get_db),
    _user: AppUser = Depends(get_current_user),
) -> GridSchemaResponse:
    spec = grid_service.get_schema(db, grid_code)
    rule = rule_for(spec)
    return GridSchemaResponse(
        grid_code=spec.grid_code,
        title=spec.title,
        subtitle=spec.subtitle,
        size_range=GridRange(low=rule.low, high=rule.high) if rule else None,
        fields=[
            GridFieldSchema(
                column_name=f.column_name,
                label=f.label,
                data_type=f.data_type,
                edit_mode=f.edit_mode,
                is_required=f.must_fill,
                min_value=f.min_value,
                max_value=f.max_value,
                is_key=f.is_key,
                list_values=list(f.list_values) if f.list_values else None,
                order_group=f.order_group,
                order_seq=f.order_seq,
                group_required=f.group_required,
                width=f.width,
                max_length=f.column.max_length if f.column else None,
                decimals=f.column.decimals if f.column else None,
            )
            for f in spec.fields
        ],
    )


@router.get("/{grid_code}", response_model=GridRowsResponse)
def get_grid_rows(
    grid_code: str,
    db: Session = Depends(get_db),
    _user: AppUser = Depends(get_current_user),
) -> GridRowsResponse:
    spec, rows = grid_service.list_rows(db, grid_code)
    return GridRowsResponse(grid_code=spec.grid_code, rows=rows)


@router.post("/{grid_code}", response_model=GridSaveResult)
def save_grid_rows(
    grid_code: str,
    body: GridSaveRequest,
    db: Session = Depends(get_db),
    user: AppUser = Depends(require_role(UserRole.editor, UserRole.admin)),
) -> GridSaveResult:
    outcome = grid_service.save_rows(db, grid_code, body.rows, acting_user=user.display_name)
    return GridSaveResult(inserted=outcome.inserted, updated=outcome.updated, warnings=outcome.warnings)
