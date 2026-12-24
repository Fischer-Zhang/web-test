"""Turns the MySQL errors a save can run into into something the services can
answer with a clear 409/422, instead of an unexplained 500.

Validation catches almost everything first; this is for what only the
database can know (someone else inserted the same key a moment ago, another
save holds the lock) and for a column whose limits validation missed.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from enum import Enum

from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session
from sqlalchemy.orm.exc import StaleDataError

from app.services.save_errors import (
    ConflictReason,
    SaveConflictError,
    SaveIssue,
    SaveValidationError,
)


class DbProblemKind(Enum):
    duplicate = "duplicate"  # a UNIQUE / PRIMARY KEY already holds this value
    busy = "busy"  # lost a lock fight; nothing was written, retrying may work
    invalid = "invalid"  # the column can't hold this value


@dataclass(frozen=True)
class DbProblem:
    kind: DbProblemKind
    message: str
    # Name of the violated index (duplicate) or of the column (invalid), when
    # MySQL's message says so.
    subject: str | None = None


_DUPLICATE_CODES = {1062}
# 1205 = lock wait timeout, 1213 = chosen as the deadlock victim.
_BUSY_CODES = {1205, 1213}
_INVALID_REASONS = {
    1048: "不可空白",
    1364: "不可空白",
    1406: "內容太長",
    1264: "數值超出可以儲存的範圍",
    1265: "內容不符合欄位格式",
    1366: "內容不符合欄位格式",
    1451: "還有其他資料用到，不能刪除",
    3819: "不符合資料庫的檢查規則",
}
# Can't connect / connection lost / server shutting down / too many connections.
_UNREACHABLE_CODES = {2002, 2003, 2006, 2013, 1040, 1053}

_KEY_RE = re.compile(r"for key '([^']+)'")
_COLUMN_RE = re.compile(r"[Cc]olumn '([^']+)'")


def _driver_args(exc: DBAPIError) -> tuple:
    """PyMySQL's (error number, message)."""
    return tuple(getattr(exc.orig, "args", ()))


def error_code(exc: DBAPIError) -> int | None:
    args = _driver_args(exc)
    return args[0] if args and isinstance(args[0], int) else None


def is_duplicate(exc: DBAPIError) -> bool:
    return error_code(exc) in _DUPLICATE_CODES


def is_unreachable(exc: DBAPIError) -> bool:
    return error_code(exc) in _UNREACHABLE_CODES


def explain_db_error(exc: DBAPIError, labels: Mapping[str, str] | None = None) -> DbProblem | None:
    """None when it isn't one of the errors a user can do something about --
    the caller should let those propagate. `labels` maps column names to the
    names users see on the page."""
    code = error_code(exc)
    args = _driver_args(exc)
    raw = str(args[1]) if len(args) > 1 else ""

    if code in _DUPLICATE_CODES:
        m = _KEY_RE.search(raw)
        # MySQL 8 writes "table.index"; older versions only "index".
        index = m.group(1).rsplit(".", 1)[-1] if m else None
        return DbProblem(DbProblemKind.duplicate, "資料庫中已有相同資料", index)
    if code in _BUSY_CODES:
        return DbProblem(DbProblemKind.busy, "同一批資料正有其他人在存檔")
    if code in _INVALID_REASONS:
        m = _COLUMN_RE.search(raw)
        column = m.group(1) if m else None
        label = (labels or {}).get(column or "", column)
        reason = _INVALID_REASONS[code]
        return DbProblem(DbProblemKind.invalid, f"{label} {reason}" if label else reason, column)
    return None


@contextmanager
def refusals_explained(
    db: Session,
    labels: Mapping[str, str],
    *,
    on_duplicate: Callable[[DbProblem], SaveConflictError],
    row: int = 0,
    name: str = "",
    stale: Sequence[str] = (),
) -> Iterator[None]:
    """Wrap the statements that write a save: whatever the database refuses is
    rolled back and re-raised as the error the page knows how to show.
    `row`/`name` say which submitted row is being written, `stale` what to
    list when SQLAlchemy finds that a row's version has moved on (leave it
    out if it can't be told which row that was). `on_duplicate` runs after
    the rollback, so it can look things up."""
    try:
        yield
    except StaleDataError:
        db.rollback()
        raise SaveConflictError(ConflictReason.stale, conflicts=stale) from None
    except DBAPIError as exc:
        db.rollback()
        problem = explain_db_error(exc, labels)
        if problem is None:
            raise
        if problem.kind is DbProblemKind.busy:
            raise SaveConflictError(ConflictReason.busy) from None
        if problem.kind is DbProblemKind.duplicate:
            raise on_duplicate(problem) from None
        columns = (problem.subject,) if problem.subject else ()
        raise SaveValidationError([SaveIssue(row, name, columns, problem.message)]) from None
