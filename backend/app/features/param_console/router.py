"""預設值參數主控台: everything below /api/param-console."""

from __future__ import annotations

from fastapi import APIRouter

from app.features.param_console.routes import (
    anneal_report,
    change_log,
    dashboard,
    furnace,
    grids,
    lookups,
    overview,
    prop_catalog,
    resolve,
    steel_grades,
    tolerances,
)

router = APIRouter()
router.include_router(dashboard.router)
router.include_router(overview.router)
router.include_router(change_log.router)
router.include_router(grids.router)
router.include_router(prop_catalog.router)
router.include_router(resolve.router)
router.include_router(steel_grades.router)
router.include_router(lookups.router)
router.include_router(tolerances.router)
router.include_router(furnace.router)
router.include_router(anneal_report.router)
