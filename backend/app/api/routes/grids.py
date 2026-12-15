from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_role
from app.db.session import get_db
from app.models.app_user import AppUser, UserRole
from app.schemas.grid import (
    GridFieldSchema,
    GridListItem,
    GridRowsResponse,
    GridSaveRequest,
    GridSaveResult,
    GridSchemaResponse,
)
from app.services.grid_engine import service as grid_service
from app.services.grid_engine.errors import GridConflictError, GridValidationError

router = APIRouter(prefix="/api/grids", tags=["grids"])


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
    return GridSchemaResponse(
        grid_code=spec.grid_code,
        title=spec.title,
        subtitle=spec.subtitle,
        fields=[
            GridFieldSchema(
                column_name=f.column_name,
                label=f.label,
                data_type=f.data_type,
                edit_mode=f.edit_mode,
                is_required=f.is_required,
                min_value=f.min_value,
                max_value=f.max_value,
                is_key=f.is_key,
                list_values=list(f.list_values) if f.list_values else None,
                order_group=f.order_group,
                order_seq=f.order_seq,
                group_required=f.group_required,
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
    try:
        result = grid_service.save_rows(db, grid_code, body.rows, acting_user=user.display_name)
    except GridValidationError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail={"errors": exc.errors}) from exc
    except GridConflictError as exc:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            detail={"conflicts": exc.conflicts, "duplicates": exc.duplicates},
        ) from exc
    return GridSaveResult(**result)
