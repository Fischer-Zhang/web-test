"""Errors that any endpoint can answer with (app/api/errors.py)."""

from __future__ import annotations

import pymysql
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError, ProgrammingError

from app.db.session import get_db
from app.main import app
from app.services.db_errors import refusals_explained
from app.services.save_errors import ConflictReason, SaveConflictError


@pytest.fixture
def database_raises():
    def _set(error: Exception) -> None:
        def broken_db():
            raise error
            yield

        app.dependency_overrides[get_db] = broken_db

    yield _set
    app.dependency_overrides.clear()


@pytest.mark.parametrize("code", [2003, 2006, 2013])
def test_database_out_of_reach_is_a_503_that_says_so(database_raises, code):
    database_raises(OperationalError("SELECT 1", {}, pymysql.err.OperationalError(code, "no route")))
    resp = TestClient(app).get("/api/dashboard")
    assert resp.status_code == 503
    assert "連不上資料庫" in resp.json()["detail"]
    assert "no route" not in resp.text  # nothing internal in the answer


@pytest.mark.parametrize("code", [1205, 1213])
def test_losing_a_lock_fight_asks_to_save_again(db_session, code):
    def raise_it() -> None:
        with refusals_explained(
            db_session, {}, on_duplicate=lambda _: SaveConflictError(ConflictReason.duplicate)
        ):
            raise OperationalError("UPDATE", {}, pymysql.err.OperationalError(code, "Deadlock found"))

    with pytest.raises(SaveConflictError) as caught:
        raise_it()
    assert caught.value.reason is ConflictReason.busy
    assert "再按一次儲存" in caught.value.message


def test_any_other_database_error_stays_a_500(database_raises):
    database_raises(ProgrammingError("SELEC", {}, pymysql.err.ProgrammingError(1064, "syntax")))
    resp = TestClient(app, raise_server_exceptions=False).get("/api/dashboard")
    assert resp.status_code == 500
    assert "syntax" not in resp.text
