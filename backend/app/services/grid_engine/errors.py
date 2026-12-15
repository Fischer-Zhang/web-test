from __future__ import annotations


class GridValidationError(Exception):
    """Field/row validation failed before any write was attempted -- mirrors
    VBA DoSave's pre-transaction `errs <> ""` check. Nothing touched the DB.
    """

    def __init__(self, errors: list[str]) -> None:
        super().__init__("; ".join(errors))
        self.errors = errors


class GridConflictError(Exception):
    """At least one update's WHERE clause matched zero rows (someone else
    changed or deleted it first) or more than one (the identifying columns
    didn't uniquely identify a row), or an insert collided with an existing
    row. Mirrors VBA DoSave's post-attempt conflicts/dups check: the whole
    transaction is rolled back, nothing from this save is persisted.
    """

    def __init__(self, conflicts: list[str], duplicates: list[str]) -> None:
        super().__init__("; ".join(conflicts + duplicates))
        self.conflicts = conflicts
        self.duplicates = duplicates
