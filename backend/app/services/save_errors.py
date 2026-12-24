"""What a save can be refused with -- one shape for all three editors (通用
表格, 鋼種, 公差), so the page needs only one way to show a failed save (see
frontend/src/utils/apiError.ts). app/api/errors.py turns these into HTTP
responses. Whichever it is, nothing of the save was stored.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from enum import Enum


class ConflictReason(str, Enum):
    """Each asks something else of the user."""

    stale = "stale"  # someone else changed or deleted it first: reload
    duplicate = "duplicate"  # there is one like it already: change the data
    busy = "busy"  # another save was holding the lock: just save again


_DEFAULT_MESSAGES = {
    ConflictReason.stale: "以下資料在你編輯期間已被其他人修改或刪除，這次沒有儲存任何資料",
    ConflictReason.duplicate: "以下資料和資料庫中的資料重複，這次沒有儲存任何資料",
    ConflictReason.busy: "同一批資料正有其他人在存檔，這次沒有儲存任何資料，請稍後再按一次儲存",
}
# When it only came out while writing, so it can't be told which row it was.
_STALE_WITHOUT_DETAILS = "存檔的同時，有其他人剛好也改了同一批資料，這次沒有儲存任何資料"


@dataclass(frozen=True)
class SaveIssue:
    """One problem, plus the cells it is about so the page can mark them -- a
    list of messages alone leaves the user hunting for the right cell in a
    table of a hundred rows."""

    row: int  # position in the submitted list
    name: str  # what the row is called: its key, or "新增的第 n 筆"
    columns: tuple[str, ...]
    message: str

    @property
    def text(self) -> str:
        return f"‧{self.name}：{self.message}" if self.name else f"‧{self.message}"

    def as_dict(self) -> dict[str, object]:
        return {"row": self.row, "columns": list(self.columns), "message": self.message}


class SaveValidationError(Exception):
    """The data itself breaks a rule; the user has to change it."""

    def __init__(self, issues: Sequence[SaveIssue]) -> None:
        self.issues = list(issues)
        self.errors = [i.text for i in issues]
        super().__init__("; ".join(self.errors))


class SaveConflictError(Exception):
    """The data is fine by itself but clashes with what is in the database.
    `conflicts` and `duplicates` say what with, one line each."""

    def __init__(
        self,
        reason: ConflictReason,
        message: str | None = None,
        *,
        conflicts: Sequence[str] = (),
        duplicates: Sequence[str] = (),
        issues: Sequence[SaveIssue] = (),
    ) -> None:
        self.reason = reason
        if message is None:
            message = _DEFAULT_MESSAGES[reason]
            if reason is ConflictReason.stale and not conflicts:
                message = _STALE_WITHOUT_DETAILS
        self.message = message
        self.conflicts = list(conflicts)
        self.duplicates = list(duplicates)
        self.issues = list(issues)
        super().__init__("; ".join([self.message, *conflicts, *duplicates]))
