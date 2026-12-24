"""Turns the errors that can come out of any endpoint into responses, so that
each of them has one wording and one shape no matter which page asked."""

from __future__ import annotations

from fastapi import FastAPI, Request, status
from fastapi.responses import JSONResponse
from sqlalchemy.exc import DBAPIError

from app.services.db_errors import is_unreachable
from app.services.save_errors import SaveConflictError, SaveValidationError


def _save_refused(_request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, SaveValidationError)
    detail = {"errors": exc.errors, "issues": [i.as_dict() for i in exc.issues]}
    return JSONResponse({"detail": detail}, status.HTTP_422_UNPROCESSABLE_CONTENT)


def _save_conflict(_request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, SaveConflictError)
    detail = {
        "reason": exc.reason.value,
        "message": exc.message,
        "conflicts": exc.conflicts,
        "duplicates": exc.duplicates,
        "issues": [i.as_dict() for i in exc.issues],
    }
    return JSONResponse({"detail": detail}, status.HTTP_409_CONFLICT)


def _database_error(_request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, DBAPIError)
    if not is_unreachable(exc):
        raise exc  # a bug: let it be logged and answered as a 500 like any other
    return JSONResponse(
        {"detail": "目前連不上資料庫，請稍後再試；如果一直這樣，請通知系統管理者。"},
        status.HTTP_503_SERVICE_UNAVAILABLE,
    )


def register_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(SaveValidationError, _save_refused)
    app.add_exception_handler(SaveConflictError, _save_conflict)
    app.add_exception_handler(DBAPIError, _database_error)
