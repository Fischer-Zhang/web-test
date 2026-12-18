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
range overlaps another segment of the same group (see
_find_range_overlaps). Value-only edits are deliberately not checked, so
overlapping rows that already exist in the data never block an unrelated
edit. This is what makes the front end's "insert a split point" (one
existing segment shrinks, one new segment fills the rest) safe to express
as an ordinary batch save.

Two saves that each add a range to the same group and overlap only *each
other* can't both commit: the overlap check is a locking read (SELECT ...
FOR UPDATE), which is a current read that waits on the other save's
uncommitted row instead of reading around it. Whichever save checks second
either sees the first one's committed rows and fails with the overlap error,
or the two end up waiting on each other and InnoDB aborts one as a deadlock
victim, which _lock_failures_as_conflict reports as an ordinary 409.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.orm import Session, attributes
from sqlalchemy.orm.exc import StaleDataError

from app.models.legacy import ToleranceSegment, ToleranceValue
from app.schemas.tolerance import ToleranceSegmentSaveItem, ToleranceValuePayload
from app.services.change_log import write_log
from app.services.lookups import PROCESS_STATE_VALUES

_TOL_MIN = Decimal("0")
_TOL_MAX = Decimal("10")


class ToleranceValidationError(Exception):
    def __init__(self, errors: list[str]) -> None:
        super().__init__("; ".join(errors))
        self.errors = errors


class ToleranceConflictError(Exception):
    def __init__(self, conflicts: list[str], duplicates: list[str]) -> None:
        super().__init__("; ".join(conflicts + duplicates))
        self.conflicts = conflicts
        self.duplicates = duplicates


def _dec(value: float) -> Decimal:
    return Decimal(str(value))


def _num_equal(a: object, b: object) -> bool:
    return Decimal(str(a)) == Decimal(str(b))


def list_tolerance_segments(db: Session) -> list[ToleranceSegment]:
    stmt = select(ToleranceSegment).order_by(
        ToleranceSegment.shape, ToleranceSegment.shape_param, ToleranceSegment.size_gt
    )
    return list(db.scalars(stmt).all())


def _validate_values(values: list[ToleranceValuePayload], who: str) -> list[str]:
    errors: list[str] = []
    if not values:
        errors.append(f"‧{who}：至少要填一個製程狀態的公差值")
    seen: set[str] = set()
    for v in values:
        if v.process_state not in PROCESS_STATE_VALUES:
            errors.append(f"‧{who}：製程狀態「{v.process_state}」不是有效值")
        if v.process_state in seen:
            errors.append(f"‧{who}：製程狀態「{v.process_state}」重複")
        seen.add(v.process_state)
        for label, raw in (("公差(-)", v.tol_minus), ("公差(+)", v.tol_plus)):
            d = _dec(raw)
            if not (_TOL_MIN <= d <= _TOL_MAX):
                errors.append(f"‧{who}：{label} 必須介於 0–10")
            elif d != d.quantize(Decimal("0.001")):
                errors.append(f"‧{who}：{label} 最多只能有 3 位小數")
    return errors


_SIZE_MAX = Decimal("99999.99")  # tolerance_segments.size_gt/size_le is DECIMAL(7,2)


def _validate_text_field(value: str, label: str, who: str) -> list[str]:
    # code/shape/shape_param are all VARCHAR(16); a value past that length
    # would otherwise only fail inside db.flush() as an uncaught DataError
    # (MySQL's strict sql_mode rejects truncation) instead of a clean 422.
    errors: list[str] = []
    if not value.strip():
        errors.append(f"‧{who}：{label} 不可空白")
    elif len(value) > 16:
        errors.append(f"‧{who}：{label} 不可超過 16 個字")
    return errors


def _validate_size(value: float, label: str, who: str) -> list[str]:
    errors: list[str] = []
    d = _dec(value)
    if not (Decimal("0") <= d <= _SIZE_MAX):
        errors.append(f"‧{who}：{label} 必須介於 0–{_SIZE_MAX}")
    elif d != d.quantize(Decimal("0.01")):
        errors.append(f"‧{who}：{label} 最多只能有 2 位小數")
    return errors


def validate_segment(item: ToleranceSegmentSaveItem, who: str) -> list[str]:
    errors: list[str] = []
    errors.extend(_validate_text_field(item.code, "代碼", who))
    errors.extend(_validate_text_field(item.shape, "形狀", who))
    errors.extend(_validate_text_field(item.shape_param, "參數", who))
    errors.extend(_validate_size(item.size_gt, "尺寸下界", who))
    errors.extend(_validate_size(item.size_le, "尺寸上界", who))
    if item.size_gt >= item.size_le:
        errors.append(f"‧{who}：尺寸下界 必須小於 尺寸上界")
    errors.extend(_validate_values(item.values, who))
    return errors


def _values_changed(old: list[ToleranceValue], new: list[ToleranceValuePayload]) -> bool:
    old_by_state = {v.process_state: v for v in old}
    new_by_state = {v.process_state: v for v in new}
    if old_by_state.keys() != new_by_state.keys():
        return True
    return any(
        not _num_equal(old_by_state[state].tol_minus, new_by_state[state].tol_minus)
        or not _num_equal(old_by_state[state].tol_plus, new_by_state[state].tol_plus)
        for state in old_by_state
    )


def _diff_and_apply(segment: ToleranceSegment, item: ToleranceSegmentSaveItem) -> list[str]:
    notes: list[str] = []
    if segment.code != item.code:
        notes.append(f"代碼 原值 {segment.code}->{item.code}")
        segment.code = item.code
    if segment.shape != item.shape:
        notes.append(f"形狀 原值 {segment.shape}->{item.shape}")
        segment.shape = item.shape
    if segment.shape_param != item.shape_param:
        notes.append(f"參數 原值 {segment.shape_param}->{item.shape_param}")
        segment.shape_param = item.shape_param
    if not _num_equal(segment.size_gt, item.size_gt):
        notes.append(f"尺寸下界 原值 {segment.size_gt}->{item.size_gt}")
        segment.size_gt = _dec(item.size_gt)
    if not _num_equal(segment.size_le, item.size_le):
        notes.append(f"尺寸上界 原值 {segment.size_le}->{item.size_le}")
        segment.size_le = _dec(item.size_le)

    if _values_changed(segment.values, item.values):
        old_by_state = {v.process_state: v for v in segment.values}
        new_by_state = {v.process_state: v for v in item.values}
        for state in sorted(old_by_state.keys() - new_by_state.keys()):
            notes.append(f"{state} 移除公差值")
        for state in sorted(new_by_state.keys() - old_by_state.keys()):
            v = new_by_state[state]
            notes.append(f"{state} 新增公差 -{v.tol_minus}/+{v.tol_plus}")
        for state in sorted(old_by_state.keys() & new_by_state.keys()):
            old_v, new_v = old_by_state[state], new_by_state[state]
            minus_changed = not _num_equal(old_v.tol_minus, new_v.tol_minus)
            plus_changed = not _num_equal(old_v.tol_plus, new_v.tol_plus)
            if minus_changed or plus_changed:
                old_text = f"-{old_v.tol_minus}/+{old_v.tol_plus}"
                new_text = f"-{new_v.tol_minus}/+{new_v.tol_plus}"
                notes.append(f"{state} 原值 {old_text} -> {new_text}")
        segment.values = [
            ToleranceValue(
                process_state=v.process_state, tol_minus=_dec(v.tol_minus), tol_plus=_dec(v.tol_plus)
            )
            for v in item.values
        ]
    return notes


# MySQL error numbers for "this transaction lost a lock fight": 1205 = lock
# wait timeout, 1213 = chosen as the deadlock victim. Either way nothing from
# this save was written.
_LOCK_ERROR_CODES = {1205, 1213}
_LOCK_BUSY_MESSAGE = "(同一組公差段正有其他人在存檔，整批未儲存，請重新整理後再試)"


@contextmanager
def _lock_failures_as_conflict(db: Session) -> Iterator[None]:
    """Report "lost a lock fight" (e.g. two saves into the same group waiting
    on each other's uncommitted rows) as the same clean 409 as every other
    concurrent-edit conflict, instead of letting it surface as a 500."""
    try:
        yield
    except OperationalError as exc:
        args = getattr(exc.orig, "args", ())
        if args and args[0] in _LOCK_ERROR_CODES:
            db.rollback()
            raise ToleranceConflictError([_LOCK_BUSY_MESSAGE], []) from None
        raise


def _fmt_size(value: Decimal) -> str:
    return format(value.quantize(Decimal("0.01")), "f")


def _find_range_overlaps(db: Session, segments: list[ToleranceSegment]) -> list[str]:
    """Error messages for every segment in `segments` (already flushed, so it
    has an id and its final range) whose range overlaps another segment of
    the same (shape, shape_param) group.

    Two ranges (a, b] and (c, d] overlap exactly when a < d and c < b, so
    adjacent ranges such as (0, 3] and (3, 6] don't. Each query is a locking
    read, not a plain SELECT: a plain SELECT reads this transaction's
    snapshot, which can't see a row another save has since committed, nor
    wait for one it hasn't committed yet -- either way two concurrent saves
    could each pass the check and then both commit. Each pair is reported
    once even when both of its segments were touched.
    """
    errors: list[str] = []
    reported: set[frozenset[int]] = set()
    for seg in segments:
        stmt = (
            select(
                ToleranceSegment.id,
                ToleranceSegment.code,
                ToleranceSegment.size_gt,
                ToleranceSegment.size_le,
            )
            .where(
                ToleranceSegment.shape == seg.shape,
                ToleranceSegment.shape_param == seg.shape_param,
                ToleranceSegment.id != seg.id,
                ToleranceSegment.size_gt < seg.size_le,
                ToleranceSegment.size_le > seg.size_gt,
            )
            .order_by(ToleranceSegment.size_gt)
            .with_for_update()
        )
        for other_id, other_code, other_gt, other_le in db.execute(stmt):
            pair = frozenset((seg.id, other_id))
            if pair in reported:
                continue
            reported.add(pair)
            errors.append(
                f"‧{seg.code}：尺寸範圍 {_fmt_size(seg.size_gt)}–{_fmt_size(seg.size_le)} "
                f"與同組（{seg.shape}／{seg.shape_param}）的 {other_code}"
                f"（{_fmt_size(other_gt)}–{_fmt_size(other_le)}）重疊"
            )
    return errors


def save_tolerances(
    db: Session, segments: list[ToleranceSegmentSaveItem], *, acting_user: str
) -> dict[str, int]:
    errors: list[str] = []
    conflicts: list[str] = []
    to_insert: list[ToleranceSegmentSaveItem] = []
    to_update: list[tuple[ToleranceSegment, ToleranceSegmentSaveItem]] = []
    seen_ids: set[int] = set()
    # Ids of the to_update segments whose shape/param/size range changes (as
    # opposed to code or values only) -- only those need the overlap check.
    range_changed_ids: set[int] = set()

    for idx, item in enumerate(segments):
        who = f"第 {idx + 1} 段" + ("（新增）" if item.id is None else "")
        item_errors = validate_segment(item, who)
        if item_errors:
            errors.extend(item_errors)
            continue

        if item.id is None:
            to_insert.append(item)
            continue

        # Without this, the same id appearing twice in one batch would pass
        # the version check both times (mutation is deferred until after
        # this loop) and queue two edits against the same ORM object --
        # the second _diff_and_apply() would silently overwrite the
        # first's changes instead of either being rejected cleanly.
        if item.id in seen_ids:
            errors.append(f"‧{who}：同一批次裡重複出現這個公差段，請分開送出")
            continue
        seen_ids.add(item.id)

        segment = db.get(ToleranceSegment, item.id)
        if segment is None:
            errors.append(f"‧{who}：找不到這筆公差段（可能已被刪除），請重新整理後再試")
            continue
        if item.version != segment.version:
            conflicts.append(segment.code)
            continue

        range_changed = (
            segment.shape != item.shape
            or segment.shape_param != item.shape_param
            or not _num_equal(segment.size_gt, item.size_gt)
            or not _num_equal(segment.size_le, item.size_le)
        )
        changed = range_changed or segment.code != item.code or _values_changed(segment.values, item.values)
        if changed:
            to_update.append((segment, item))
            if range_changed:
                range_changed_ids.add(segment.id)

    if errors:
        raise ToleranceValidationError(errors)
    if conflicts:
        raise ToleranceConflictError(conflicts, [])
    if not to_insert and not to_update:
        return {"inserted": 0, "updated": 0}

    log_rows: list[tuple[str, str, str]] = []

    for segment, item in to_update:
        notes = _diff_and_apply(segment, item)
        if notes:
            segment.updated_by = acting_user
            # Force this row into the flush even when acting_user happens to
            # equal what updated_by already was (e.g. the same editor saving
            # twice in a row): a plain attribute assignment to an unchanged
            # value is otherwise optimised away by SQLAlchemy's history
            # tracking, which would silently skip the UPDATE -- and with it,
            # version_id_col's increment -- even though tolerance_values
            # genuinely changed. Confirmed by reproducing this exact miss
            # (query log showed only the tolerance_values UPDATE, no
            # tolerance_segments UPDATE at all) before adding this line.
            attributes.flag_modified(segment, "updated_by")
            for note in notes:
                log_rows.append(("修改", segment.code, note))

    new_segments: list[ToleranceSegment] = []
    for item in to_insert:
        segment = ToleranceSegment(
            code=item.code,
            shape=item.shape,
            shape_param=item.shape_param,
            size_gt=_dec(item.size_gt),
            size_le=_dec(item.size_le),
            created_by=acting_user,
            updated_by=acting_user,
        )
        segment.values = [
            ToleranceValue(
                process_state=v.process_state, tol_minus=_dec(v.tol_minus), tol_plus=_dec(v.tol_plus)
            )
            for v in item.values
        ]
        db.add(segment)
        new_segments.append(segment)
        log_rows.append(("新增", item.code, "新增公差段"))

    with _lock_failures_as_conflict(db):
        try:
            db.flush()
        except StaleDataError:
            db.rollback()
            raise ToleranceConflictError(["(有公差段在存檔當下被其他人修改，整批未儲存)"], []) from None
        except IntegrityError:
            db.rollback()
            raise ToleranceConflictError([], ["(代碼或形狀/參數/尺寸範圍與既有資料重複)"]) from None

        # The overlap check needs the final ranges (flushed, so it also sees
        # the other segments of this same batch) and a locking read.
        range_touched = [seg for seg, _ in to_update if seg.id in range_changed_ids] + new_segments
        overlaps = _find_range_overlaps(db, range_touched)
    if overlaps:
        db.rollback()
        raise ToleranceValidationError(overlaps)

    for action, code, note in log_rows:
        write_log(
            db,
            action_type=action,
            table_name="tolerance_segments",
            record_key=code,
            changed_by=acting_user,
            change_note=note,
        )

    db.commit()
    return {"inserted": len(to_insert), "updated": len(to_update)}
