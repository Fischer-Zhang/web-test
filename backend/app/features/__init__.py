"""The functions of the site, one package each, with a function's own routes,
rules, schemas and tables. They are found by themselves: a new function is a
new folder here and nothing else, so people who work on different functions
never have to change the same file.

A function uses its own files and the shared ones (app/api, app/core, app/db,
app/models, app/schemas, app/services), and never another function's.
tests/test_features.py checks that.
"""

from __future__ import annotations

import importlib
import importlib.util
import pkgutil

from fastapi import APIRouter, Depends

from app.api.deps import get_current_user


def names() -> list[str]:
    return sorted(found.name for found in pkgutil.iter_modules(__path__) if found.ispkg)


def features_router() -> APIRouter:
    """The `router` in every function's router.py, below an address that comes
    from the name of the folder: param_console answers /api/param-console/...

    All of it is only for people who are logged in, even where a route forgets
    to ask. Who may change something is up to the routes (require_role).
    """
    every = APIRouter(prefix="/api", dependencies=[Depends(get_current_user)])
    for name in names():
        router = importlib.import_module(f"{__name__}.{name}.router").router
        every.include_router(router, prefix=f"/{name.replace('_', '-')}")
    return every


def import_models() -> None:
    """For Alembic, which only knows the tables whose models were imported."""
    for name in names():
        if importlib.util.find_spec(f"{__name__}.{name}.models"):
            importlib.import_module(f"{__name__}.{name}.models")
