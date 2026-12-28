from __future__ import annotations

import pytest
from sqlalchemy import text

from app.db.session import SessionLocal


@pytest.fixture
def legacy_db():
    """A session for setting up/tearing down rows directly in the legacy
    (Excel-owned) tables, via real commits -- visible to the separate
    session each API request gets through its own app.db.session.get_db call,
    same as db_session is for app_users in test_auth.py's _make_user.

    Yields (session, cleanup_statements): append (sql, params) tuples to the
    second item and they run in reverse order after the test (success or
    failure) -- reverse order so a child row (e.g. steel_annealing) is always
    deleted before the parent it has a foreign key.
    """
    with SessionLocal() as db:
        cleanup_stmts: list[tuple[str, dict]] = []
        yield db, cleanup_stmts
        for sql, params in reversed(cleanup_stmts):
            db.execute(text(sql), params)
        db.commit()
