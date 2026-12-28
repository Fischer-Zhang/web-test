"""Tolerance list -- a bespoke (not grid-engine-driven) batch-edit form
covering tolerance_segments + its nested tolerance_values, port of VBA
SteelConsole.Tol_Save (db/business-rules.md §9).

Concurrency (db/business-rules.md §3 "公差" -- mode 2, distinct from
steel_grades' mode 1 even though both use SQLAlchemy's version_id_col):
tolerance_segments.version locks the *whole segment* (its own columns and
every value row under it), and a save can touch many segments at once, so
the whole batch must be all-or-nothing -- one stale segment rolls back
every other segment's change too, not just its own. This is done with an
explicit pre-check (compare the client's believed version against the
freshly-loaded one for every touched segment, collect ALL mismatches
before mutating anything) rather than relying on the StaleDataError
SQLAlchemy's version_id_col raises on an actual UPDATE-time mismatch --
that exception is still caught as a narrow-race-window safety net, but
pre-checking is what lets the error response list every conflicting
segment, not just whichever one SQLAlchemy's flush happened to hit first.

Range overlap: ranges are (size_gt, size_le], so (0, 3] and (3, 6] are
adjacent, not overlapping. The table's only range-related constraint,
uk_segment (shape, shape_param, size_gt), just stops two segments of one
(shape, shape_param) group sharing a *lower bound* -- (0, 3] and (1, 4]
used to save fine side by side. A save now also rejects any segment it
inserts, or whose shape/param/size range it changes, if afterwards that
range overlaps another segment of the same group (see _overlap_issues).
Value-only edits are deliberately not checked, so overlapping rows that
already exist in the data never block an unrelated edit. This is what makes
the front end's "insert a split point" (one existing segment shrinks, one
new segment fills the rest) and "merge" (one segment grows over another that
is deleted) safe to express as an ordinary batch save.

The overlap check runs twice. First on the expected result, before anything
is written, because that can name the segments involved -- once a unique key
has refused the batch, all MySQL says is which key it was. Then again on the
written rows: two saves that each add a range to the same group and overlap
only *each other* can't both commit, because the second check is a locking
read (SELECT ... FOR UPDATE), which is a current read that waits on the other
save's uncommitted row instead of reading around it. Whichever save checks
second either sees the first one's committed rows and fails with the overlap
error, or the two end up waiting on each other and InnoDB aborts one as a
deadlock victim, which refusals_explained() reports as an ordinary 409.
"""

from __future__ import annotations

from collections.abc import Collection, Iterable, Sequence
from dataclasses import dataclass
from decimal import Decimal
from itertools import combinations
from typing import Any

from sqlalchemy import select, update
from sqlalchemy.orm import Session, attributes, selectinload

from app.features.param_console.models import ToleranceSegment, ToleranceValue
from app.features.param_console.schemas.tolerance import ToleranceSegmentDelete, ToleranceSegmentSaveItem
from app.features.param_console.services.change_log import write_log
from app.features.param_console.services.formatting import change_note, fit, plain_number, typed_text
from app.features.param_console.services.lookups import PROCESS_STATE_VALUES
from app.features.param_console.services.number_rules import NumberRule, as_decimal
from app.services.db_errors import refusals_explained
from app.services.save_errors import (
    ConflictReason,
    SaveConflictError,
    SaveIssue,
    SaveValidationError,
)

_TEXT_LABELS = {"code": "代碼", "shape": "形狀", "shape_param": "參數"}
_SIZE_LABELS = {"size_gt": "尺寸下界", "size_le": "尺寸上界"}
_LABELS = {**_TEXT_LABELS, **_SIZE_LABELS}
_RANGE_COLUMNS = ("shape", "shape_param", "size_gt", "size_le")
_SIZE_RULE = NumberRule(0, Decimal("99999.99"), 2, required=True)  # DECIMAL(7,2)

_VALUE_LABELS = {"tol_minus": "公差(-)", "tol_plus": "公差(+)"}
# What Excel calls the same two in change_log, which both write to.
_VALUE_LOG_LABELS = ("下限(-)", "上限(+)")
_VALUE_RULE = NumberRule(0, 10, 3, required=True)

# (action_type, table_name, record_key, change_note)
_LogRow = tuple[str, str, str, str]
# Both tolerances of one process state, minus first.
_Pair = tuple[Decimal | None, Decimal | None]


def list_tolerance_segments(db: Session) -> list[ToleranceSegment]:
    stmt = (
        select(ToleranceSegment)
        .options(selectinload(ToleranceSegment.values))  # one query for all of them, not one per segment
        .order_by(ToleranceSegment.shape, ToleranceSegment.shape_param, ToleranceSegment.size_gt)
    )
    return list(db.scalars(stmt).all())


def _dec(value: float | None) -> Decimal | None:
    return None if value is None else as_decimal(value)


def _max_length(column: str) -> int:
    return ToleranceSegment.__table__.c[column].type.length  # type: ignore[attr-defined]


@dataclass
class _Edit:
    """One submitted segment that differs from what is stored."""

    row: int  # position in the request
    name: str  # how messages call it: its stored code
    segment: ToleranceSegment | None  # None for a new one, until it is written
    fields: dict[str, Any]  # every column in _LABELS
    values: dict[str, _Pair]  # by process state
    changed: tuple[str, ...]  # which of `fields` differ from what is stored
    values_changed: bool

    @property
    def moves(self) -> bool:
        """Whether this save decides which sizes the segment covers."""
        return any(c in _RANGE_COLUMNS for c in self.changed)


def _stored_values(segment: ToleranceSegment) -> dict[str, _Pair]:
    return {v.process_state: (v.tol_minus, v.tol_plus) for v in segment.values}


def _read(
    row: int, item: ToleranceSegmentSaveItem, segment: ToleranceSegment | None, *, new_name: str
) -> _Edit:
    fields: dict[str, Any] = {
        c: typed_text(getattr(item, c), getattr(segment, c, None)) or "" for c in _TEXT_LABELS
    }
    fields |= {c: _dec(getattr(item, c)) for c in _SIZE_LABELS}
    values = {v.process_state: (_dec(v.tol_minus), _dec(v.tol_plus)) for v in item.values}
    return _Edit(
        row=row,
        name=segment.code if segment else fields["code"] or new_name,
        segment=segment,
        fields=fields,
        values=values,
        changed=tuple(c for c in _LABELS if segment is None or fields[c] != getattr(segment, c)),
        values_changed=segment is None or values != _stored_values(segment),
    )


def _field_issues(edit: _Edit, item: ToleranceSegmentSaveItem) -> list[SaveIssue]:
    issues: list[SaveIssue] = []

    def add(columns: tuple[str, ...], message: str) -> None:
        issues.append(SaveIssue(edit.row, edit.name, columns, message))

    for column, label in _TEXT_LABELS.items():
        text, limit = edit.fields[column], _max_length(column)
        if not text:
            add((column,), f"{label} 不可空白")
        elif len(text) > limit:
            add((column,), f"{label} 不可超過 {limit} 個字")
    problems = {c: _SIZE_RULE.problem(edit.fields[c]) for c in _SIZE_LABELS}
    for column, problem in problems.items():
        if problem:
            add((column,), f"{_SIZE_LABELS[column]} {problem}")
    if not any(problems.values()) and edit.fields["size_gt"] >= edit.fields["size_le"]:
        add(("size_gt", "size_le"), "尺寸下界 必須小於 尺寸上界")

    if not item.values:
        add((), "至少要填一個製程狀態的公差值")
    seen: set[str] = set()
    for v in item.values:
        state = v.process_state
        if state not in PROCESS_STATE_VALUES:
            add((), f"製程狀態「{state}」不是有效值")
        if state in seen:
            add((), f"製程狀態「{state}」重複")
        seen.add(state)
        for column, label in _VALUE_LABELS.items():
            value_problem = _VALUE_RULE.problem(getattr(v, column))
            if value_problem:
                add((f"{state}.{column}",), f"{state} {label} {value_problem}")
    return issues


@dataclass(frozen=True)
class _Span:
    """Where one segment sits once this save is done."""

    code: str
    shape: str
    shape_param: str
    size_gt: Decimal
    size_le: Decimal
    # Position in the request if this save decides the range / the code. None
    # means it was like that before, which is not this save's problem.
    range_row: int | None = None
    code_row: int | None = None

    @property
    def group(self) -> tuple[str, str]:
        return self.shape.casefold(), self.shape_param.casefold()

    @property
    def sizes(self) -> str:
        return f"{plain_number(self.size_gt)}–{plain_number(self.size_le)}"


def _expected_spans(
    stored: Iterable[ToleranceSegment], edits: list[_Edit], deleted_ids: Collection[int]
) -> list[_Span]:
    """The table as it will look after the save."""
    replaced = {e.segment.id for e in edits if e.segment is not None}.union(deleted_ids)
    spans = [
        _Span(s.code, s.shape, s.shape_param, s.size_gt, s.size_le) for s in stored if s.id not in replaced
    ]
    for e in edits:
        code_row = e.row if "code" in e.changed else None
        spans.append(_Span(**e.fields, range_row=e.row if e.moves else None, code_row=code_row))
    return spans


def _code_issues(spans: Iterable[_Span]) -> list[SaveIssue]:
    issues: list[SaveIssue] = []
    seen: dict[str, _Span] = {}
    # The ones that keep their code go first, so that the message lands on the
    # one that was just typed.
    for span in sorted(spans, key=lambda s: s.code_row is not None):
        other = seen.setdefault(span.code.casefold(), span)
        if other is not span and span.code_row is not None:
            where = f"{other.shape}／{other.shape_param} {other.sizes}"
            message = f"代碼已經用在另一段（{where}）"
            issues.append(SaveIssue(span.code_row, span.code, ("code",), message))
    return issues


def _overlap_issues(spans: Iterable[_Span]) -> list[SaveIssue]:
    """Two ranges (a, b] and (c, d] overlap exactly when a < d and c < b, so
    adjacent ranges such as (0, 3] and (3, 6] don't. Each pair is reported
    once, even when this save moved both."""
    by_group: dict[tuple[str, str], list[_Span]] = {}
    for span in spans:
        by_group.setdefault(span.group, []).append(span)
    issues: list[SaveIssue] = []
    for group in by_group.values():
        for a, b in combinations(sorted(group, key=lambda s: (s.size_gt, s.size_le)), 2):
            if a.size_gt >= b.size_le or b.size_gt >= a.size_le:
                continue
            mine, other = (a, b) if a.range_row is not None else (b, a)
            if mine.range_row is None:
                continue
            message = (
                f"尺寸範圍 {mine.sizes} 與同組（{mine.shape}／{mine.shape_param}）的 "
                f"{other.code}（{other.sizes}）重疊"
            )
            issues.append(SaveIssue(mine.range_row, mine.code, ("size_gt", "size_le"), message))
    return issues


def _written_spans(db: Session, edits: list[_Edit]) -> list[_Span]:
    """Every segment of the groups this save moved something in, as it is in
    the table now. A locking read, not a plain SELECT: a plain SELECT reads
    this transaction's snapshot, which can't see a row another save has since
    committed, nor wait for one it hasn't committed yet -- either way two
    concurrent saves could each pass the check and then both commit."""
    moved = [e for e in edits if e.moves]
    row_of = {e.segment.id: e.row for e in moved if e.segment is not None}
    spans: list[_Span] = []
    for shape, shape_param in sorted({(e.fields["shape"], e.fields["shape_param"]) for e in moved}):
        stmt = (
            select(
                ToleranceSegment.id,
                ToleranceSegment.code,
                ToleranceSegment.shape,
                ToleranceSegment.shape_param,
                ToleranceSegment.size_gt,
                ToleranceSegment.size_le,
            )
            .where(ToleranceSegment.shape == shape, ToleranceSegment.shape_param == shape_param)
            .order_by(ToleranceSegment.size_gt)
            .with_for_update()
        )
        spans += [
            _Span(r.code, r.shape, r.shape_param, r.size_gt, r.size_le, range_row=row_of.get(r.id))
            for r in db.execute(stmt)
        ]
    return spans


def _park_unique_keys(db: Session, edits: list[_Edit]) -> None:
    """MySQL checks uk_code and uk_segment row by row while the batch is
    being written. Moving everything up one place (RO-03 becomes RO-04 while
    RO-04 becomes RO-05, or a boundary moves to where the next one was) would
    be refused halfway, although no two segments end up the same. So the
    segments whose key changes first step aside to values nobody uses; it is
    all one transaction, nobody ever sees them there. `version` is left
    alone, so the check on it still works."""
    key_columns = {"code", "shape", "shape_param", "size_gt"}
    moving = [e.segment for e in edits if e.segment is not None and key_columns.intersection(e.changed)]
    if len(moving) < 2:
        return
    for segment in moving:
        db.execute(
            update(ToleranceSegment)
            .where(ToleranceSegment.id == segment.id)
            .values(code=f"~{segment.id}", size_gt=-segment.id),
            execution_options={"synchronize_session": False},
        )
        # SQLAlchemy only writes what it knows to have changed; without this,
        # a segment that keeps its code would be left with the parked one.
        attributes.flag_modified(segment, "code")
        attributes.flag_modified(segment, "size_gt")


def _tolerance_text(pair: _Pair) -> str:
    minus, plus = (plain_number(v or 0) for v in pair)
    return f"{'0' if minus == '0' else '-' + minus}/{'0' if plus == '0' else '+' + plus}"


def _describe(segment: ToleranceSegment) -> str:
    """Everything about a segment on one line, so that a deleted one can be
    entered again from the change log."""
    values = _stored_values(segment)
    states = [s for s in PROCESS_STATE_VALUES if s in values]
    states += [s for s in values if s not in states]
    sizes = f"{plain_number(segment.size_gt)}–{plain_number(segment.size_le)}"
    tolerances = "、".join(f"{s} {_tolerance_text(values[s])}" for s in states)
    return f"{segment.shape}／{segment.shape_param} {sizes}；{tolerances}"


def _new_value(state: str, pair: _Pair) -> ToleranceValue:
    return ToleranceValue(process_state=state, tol_minus=pair[0], tol_plus=pair[1])


def _insert(db: Session, edit: _Edit, *, updated_by: str) -> list[_LogRow]:
    segment = ToleranceSegment(**edit.fields, created_by=updated_by, updated_by=updated_by)
    segment.values = [_new_value(state, pair) for state, pair in edit.values.items()]
    db.add(segment)
    edit.segment = segment
    return [("新增", "tolerance_segments", segment.code, f"新增公差段：{_describe(segment)}")]


def _update(segment: ToleranceSegment, edit: _Edit, *, updated_by: str) -> list[_LogRow]:
    """Copy the edit onto the stored segment. One log row per tolerance,
    under tolerance_values: that is how Excel writes them."""
    code = edit.fields["code"]
    logs: list[_LogRow] = []
    for column in edit.changed:
        note = change_note(_LABELS[column], getattr(segment, column), edit.fields[column])
        logs.append(("修改", "tolerance_segments", code, note))
        setattr(segment, column, edit.fields[column])

    stored = {v.process_state: v for v in segment.values}
    for state in dict.fromkeys([*PROCESS_STATE_VALUES, *stored, *edit.values]):
        old = stored.get(state)
        before: _Pair = (old.tol_minus, old.tol_plus) if old else (None, None)
        after = edit.values.get(state, (None, None))
        for label, a, b in zip(_VALUE_LOG_LABELS, before, after, strict=True):
            if a != b:
                logs.append(("修改", "tolerance_values", f"{code}|{state}", change_note(label, a, b)))
        if old is None:
            if state in edit.values:
                segment.values.append(_new_value(state, after))
        elif state not in edit.values:
            segment.values.remove(old)
        elif before != after:
            old.tol_minus, old.tol_plus = after  # type: ignore[assignment]  # validated: not blank

    segment.updated_by = updated_by
    # Force this row into the flush even when `updated_by` already was this
    # (e.g. the same editor saving twice in a row): a plain attribute
    # assignment to an unchanged value is otherwise optimised away by
    # SQLAlchemy's history tracking, which would silently skip the UPDATE --
    # and with it, version_id_col's increment -- even though tolerance_values
    # genuinely changed. Confirmed by reproducing this exact miss (query log
    # showed only the tolerance_values UPDATE, no tolerance_segments UPDATE at
    # all) before adding this line.
    attributes.flag_modified(segment, "updated_by")
    return logs


def save_tolerances(
    db: Session,
    segments: Sequence[ToleranceSegmentSaveItem],
    deleted: Sequence[ToleranceSegmentDelete] = (),
    *,
    acting_user: str,
) -> dict[str, int]:
    stored = list_tolerance_segments(db)
    by_id = {s.id: s for s in stored}
    to_delete: dict[int, ToleranceSegment] = {}
    edits: list[_Edit] = []
    conflicts: list[str] = []
    issues: list[SaveIssue] = []

    for d in deleted:
        segment = by_id.get(d.id)
        if segment is None:
            conflicts.append(f"{d.code or '要刪除的公差段'}（已經被刪除）")
        elif segment.version != d.version:
            conflicts.append(segment.code)
        else:
            to_delete[d.id] = segment

    seen_ids: set[int] = set()
    new_count = 0
    for row, item in enumerate(segments):
        segment = None
        if item.id is None:
            new_count += 1
        else:
            segment = by_id.get(item.id)
            if segment is None:
                conflicts.append(f"{item.code}（已經被刪除）")
                continue
            # Without this, the same id appearing twice in one batch would
            # pass the version check both times and queue two edits against
            # the same ORM object -- the second would silently overwrite the
            # first instead of either being rejected cleanly.
            if item.id in seen_ids or item.id in to_delete:
                message = "同一批次裡重複出現這個公差段，請分開送出"
                issues.append(SaveIssue(row, segment.code, (), message))
                continue
            seen_ids.add(item.id)
            if item.version != segment.version:
                conflicts.append(segment.code)
                continue
        edit = _read(row, item, segment, new_name=f"新增的第 {new_count} 段")
        if edit.changed or edit.values_changed:
            edits.append(edit)
            issues += _field_issues(edit, item)

    # Conflicts first: whoever has to reload anyway shouldn't be sent off to
    # correct their input before being told.
    if conflicts:
        raise SaveConflictError(ConflictReason.stale, conflicts=conflicts)
    if not issues:
        spans = _expected_spans(stored, edits, to_delete)
        issues = _code_issues(spans) + _overlap_issues(spans)
    if issues:
        raise SaveValidationError(issues)
    counts = {
        "inserted": sum(e.segment is None for e in edits),
        "updated": sum(e.segment is not None for e in edits),
        "deleted": len(to_delete),
    }
    if not edits and not to_delete:
        return counts

    # change_log keeps the full name; this column is shorter.
    updated_by = fit(acting_user, _max_length("updated_by"))
    log_rows: list[_LogRow] = []
    with refusals_explained(
        db,
        _LABELS,
        # Clashes with what was there before have been ruled out above, so
        # this one was stored in the meantime.
        on_duplicate=lambda _: SaveConflictError(ConflictReason.stale),
    ):
        for segment in to_delete.values():
            note = f"刪除公差段：{_describe(segment)}"
            log_rows.append(("刪除", "tolerance_segments", segment.code, note))
            db.delete(segment)
        # By itself, before anything else: left to one flush, SQLAlchemy
        # deletes last, and a segment that takes over the deleted one's code
        # or lower bound (= merging the two) would run into a unique key.
        db.flush()
        _park_unique_keys(db, edits)
        for edit in edits:
            if edit.segment is None:
                log_rows += _insert(db, edit, updated_by=updated_by)
            else:
                log_rows += _update(edit.segment, edit, updated_by=updated_by)
        db.flush()
        issues = _overlap_issues(_written_spans(db, edits))
    if issues:
        db.rollback()
        raise SaveValidationError(issues)

    for action, table_name, record_key, note in log_rows:
        write_log(
            db,
            action_type=action,
            table_name=table_name,
            record_key=record_key,
            changed_by=acting_user,
            change_note=note,
        )
    db.commit()
    return counts
