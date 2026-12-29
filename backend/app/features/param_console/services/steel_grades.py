"""Steel grade list/create/update -- a bespoke (not grid-engine-driven) form
covering steel_grades + its nested steel_compositions + steel_annealing,
port of VBA SteelConsole.Grade_Save (db/business-rules.md §8).

Concurrency: steel_grades.version is this table's own optimistic-lock mode
(db/business-rules.md §3, mode 1), distinct from the grid engine's
old-value-match mode. SQLAlchemy's version_id_col (see models.py)
makes the ORM itself raise StaleDataError when an UPDATE's version-matching
WHERE clause hits zero rows, which refusals_explained() turns into the same
SaveConflictError as a version mismatch detected up front. The version lock
is made to cover the *whole* aggregate (compositions and annealing included,
not just steel_grades' own columns) by always stamping `updated_by` when
anything in the aggregate changed, so even a compositions-only edit still
bumps steel_grades.version.

change_log gets one row per field, element or annealing value, under the
table it is stored in -- the way Excel writes it, so that one filter finds
the edits of both.
"""

from __future__ import annotations

from collections.abc import Iterator
from decimal import Decimal
from typing import Any

from sqlalchemy import or_, select
from sqlalchemy.orm import Session, attributes, joinedload

from app.features.param_console.models import SteelAnnealing, SteelComposition, SteelGrade
from app.features.param_console.schemas.steel_grade import (
    AnnealingPayload,
    CompositionPayload,
    SteelGradeSaveRequest,
)
from app.features.param_console.services.change_log import write_log
from app.features.param_console.services.formatting import change_note, fit, range_text, show, typed_text
from app.features.param_console.services.lookups import ELEMENT_VALUES, HARDNESS_UNIT_VALUES, STATUS_VALUES
from app.features.param_console.services.number_rules import NumberRule, as_decimal
from app.services.db_errors import DbProblem, refusals_explained
from app.services.save_errors import (
    ConflictReason,
    SaveConflictError,
    SaveIssue,
    SaveValidationError,
)

_BASIC_FIELD_LABELS = {
    "code": "代碼",
    "standard": "國籍規格",
    "category": "類別",
    "subcategory": "子類別",
    "name": "鋼種名稱",
    "short_name": "簡稱",
    "other_elements": "其他元素",
    "characteristics": "特性",
    "remarks": "備註",
}
_REQUIRED_BASIC_FIELDS = ("standard", "category", "name")
_STATUS_LABEL = "使用狀態"

# The limits are there to catch a slipped decimal point or a value typed into
# the wrong box, not to say what a sensible recipe is.
_TEMPERATURE = NumberRule(0, 2000, 0)
_PERCENT = NumberRule(0, 100, 4)
_HARDNESS = NumberRule(0, 130, 1)
# Steel doesn't get past 70 on this scale: a 98 was measured in HRB.
_HARDNESS_HRC = NumberRule(0, 80, 1)

# In the order they are logged.
_ANNEAL_LABELS = {
    "anneal_type": "退火型式",
    "ac1_temp": "AC1溫度",
    "hold_temp": "保溫溫度",
    "hold_hours": "保溫時數",
    "heat_rate": "升溫速率",
    "cool_rate": "爐冷速率",
    "cool_to_temp": "爐冷至溫度",
    "heat_treat_hardness_min": "熱處理硬度下限",
    "heat_treat_hardness_max": "熱處理硬度上限",
    "heat_treat_hardness_unit": "熱處理硬度單位",
    "forming_hardness_min": "成型加工硬度下限",
    "forming_hardness_max": "成型加工硬度上限",
    "forming_hardness_unit": "成型加工硬度單位",
}
_ANNEAL_TEXTS = ("anneal_type", "heat_treat_hardness_unit", "forming_hardness_unit")
_ANNEAL_RULES = {
    "ac1_temp": _TEMPERATURE,
    "hold_temp": NumberRule(0, 2000, 0, required=True),
    "hold_hours": NumberRule(0, 200, 1),
    "heat_rate": NumberRule(1, 2000, 0, required=True),
    "cool_rate": NumberRule(1, 2000, 0, required=True),
    "cool_to_temp": NumberRule(0, 2000, 0, required=True),
}

_LABELS = {
    **_BASIC_FIELD_LABELS,
    **_ANNEAL_LABELS,
    "status": _STATUS_LABEL,
    "element": "元素",
    "min_pct": "含量下限",
    "max_pct": "含量上限",
}

# (action_type, table_name, record_key, change_note)
_LogRow = tuple[str, str, str, str]


class SteelGradeNotFoundError(Exception):
    pass


def _max_length(model: type, column: str) -> int:
    return model.__table__.c[column].type.length  # type: ignore[attr-defined]


def _dec(value: float | None) -> Decimal | None:
    return None if value is None else as_decimal(value)


def _basic_issues(payload: SteelGradeSaveRequest) -> Iterator[SaveIssue]:
    for column, label in _BASIC_FIELD_LABELS.items():
        text = (getattr(payload, column) or "").strip()
        limit = _max_length(SteelGrade, column)
        if not text and column in _REQUIRED_BASIC_FIELDS:
            yield SaveIssue(0, "", (column,), f"{label} 不可空白")
        elif len(text) > limit:
            yield SaveIssue(0, "", (column,), f"{label} 不可超過 {limit} 個字（目前 {len(text)} 個）")
    if payload.status not in STATUS_VALUES:
        yield SaveIssue(0, "", ("status",), f"{_STATUS_LABEL} 只能是{'或'.join(STATUS_VALUES)}")


def _composition_issues(
    compositions: list[CompositionPayload], stored: dict[str, SteelComposition]
) -> Iterator[SaveIssue]:
    def issue(idx: int, columns: tuple[str, ...], message: str) -> SaveIssue:
        return SaveIssue(0, "化學成分", tuple(f"compositions.{idx}.{c}" for c in columns), message)

    if not compositions:
        yield SaveIssue(0, "化學成分", (), "至少要填一個元素")
    seen: set[str] = set()
    for idx, c in enumerate(compositions):
        if not c.element.strip():
            yield issue(idx, ("element",), f"第 {idx + 1} 列填了含量，但沒有選元素")
            continue
        # An element that is already on this grade stays allowed: Excel may
        # know one that this app's list doesn't.
        if c.element not in ELEMENT_VALUES and c.element not in stored:
            yield issue(idx, ("element",), f"「{c.element}」不在元素清單裡")
        if c.element in seen:
            yield issue(idx, ("element",), f"元素「{c.element}」重複")
        seen.add(c.element)

        for column in ("min_pct", "max_pct"):
            problem = _PERCENT.problem(getattr(c, column))
            if problem:
                yield issue(idx, (column,), f"「{c.element}」{_LABELS[column]} {problem}")
        if c.min_pct is not None and c.max_pct is not None and c.min_pct > c.max_pct:
            yield issue(idx, ("min_pct", "max_pct"), f"「{c.element}」含量下限 不可大於 含量上限")
        if c.min_pct is None and c.max_pct is None:
            old = stored.get(c.element)
            # Imported data has elements described in words only.
            if old is None or not (c.raw_text or "").strip() or c.raw_text != old.raw_text:
                yield issue(idx, ("min_pct", "max_pct"), f"「{c.element}」含量下限、上限 至少要填一個")
        if len(c.raw_text or "") > _max_length(SteelComposition, "raw_text"):
            yield issue(idx, ("min_pct", "max_pct"), f"「{c.element}」顯示文字太長")


def _annealing_issues(a: AnnealingPayload) -> Iterator[SaveIssue]:
    def issue(columns: tuple[str, ...], message: str) -> SaveIssue:
        return SaveIssue(0, "標準退火條件", tuple(f"annealing.{c}" for c in columns), message)

    wrong: set[str] = set()
    for column, rule in _ANNEAL_RULES.items():
        problem = rule.problem(getattr(a, column))
        if problem:
            wrong.add(column)
            yield issue((column,), f"{_LABELS[column]} {problem}")
    limit = _max_length(SteelAnnealing, "anneal_type")
    if len((a.anneal_type or "").strip()) > limit:
        yield issue(("anneal_type",), f"{_LABELS['anneal_type']} 不可超過 {limit} 個字")

    if (
        a.cool_to_temp is not None
        and a.hold_temp is not None
        and not wrong & {"cool_to_temp", "hold_temp"}
        and a.cool_to_temp >= a.hold_temp
    ):
        yield issue(("cool_to_temp", "hold_temp"), "爐冷至溫度 必須低於 保溫溫度")

    for kind in ("heat_treat_hardness", "forming_hardness"):
        low_column, high_column, unit_column = f"{kind}_min", f"{kind}_max", f"{kind}_unit"
        low, high = getattr(a, low_column), getattr(a, high_column)
        unit = (getattr(a, unit_column) or "").strip()
        # 20 is soft in HRB and hard in HRC: a number without its unit says nothing.
        if unit not in HARDNESS_UNIT_VALUES and (unit or low is not None or high is not None):
            yield issue((unit_column,), f"{_LABELS[unit_column]} 請選 {' 或 '.join(HARDNESS_UNIT_VALUES)}")
        rule = _HARDNESS_HRC if unit == "HRC" else _HARDNESS
        for column, value in ((low_column, low), (high_column, high)):
            problem = rule.problem(value)
            if problem:
                yield issue((column,), f"{_LABELS[column]}{f'（{unit}）' if unit else ''} {problem}")
        if low is not None and high is not None and low > high:
            yield issue((low_column, high_column), f"{_LABELS[low_column]} 不可大於 {_LABELS[high_column]}")


def validate_payload(payload: SteelGradeSaveRequest, stored: SteelGrade | None = None) -> list[SaveIssue]:
    """Port of SteelConsole.Grade_Save's checks, plus the ones Excel leaves to
    the database (lengths, storable ranges)."""
    stored_elements = {c.element: c for c in stored.compositions} if stored else {}
    issues = [*_basic_issues(payload), *_composition_issues(payload.compositions, stored_elements)]
    if payload.annealing:
        issues += _annealing_issues(payload.annealing)
    return issues


def list_steel_grades(
    db: Session, *, keyword: str | None = None, status: str | None = None
) -> list[SteelGrade]:
    stmt = select(SteelGrade).options(joinedload(SteelGrade.annealing))
    for word in (keyword or "").split():
        columns = (
            SteelGrade.name,
            SteelGrade.short_name,
            SteelGrade.code,
            SteelGrade.standard,
            SteelGrade.category,
            SteelGrade.subcategory,
        )
        stmt = stmt.where(or_(*(c.contains(word, autoescape=True) for c in columns)))
    if status:
        stmt = stmt.where(SteelGrade.status == status)
    return list(db.scalars(stmt.order_by(SteelGrade.name)).all())


def get_steel_grade(db: Session, grade_id: int) -> SteelGrade:
    grade = db.get(SteelGrade, grade_id)
    if grade is None:
        raise SteelGradeNotFoundError()
    return grade


def _apply_basic(grade: SteelGrade, payload: SteelGradeSaveRequest) -> list[str]:
    """Copy the basic fields over; returns a change note for each one that
    differs."""
    notes: list[str] = []
    for column, label in _BASIC_FIELD_LABELS.items():
        old = getattr(grade, column)
        new = typed_text(getattr(payload, column), old)
        if new != old:
            notes.append(change_note(label, old, new))
            setattr(grade, column, new)
    return notes


def composition_text(c: SteelComposition) -> str:
    return (c.raw_text or "").strip() or range_text(c.min_pct, c.max_pct)


def _apply_compositions(grade: SteelGrade, payload: list[CompositionPayload]) -> list[tuple[str, str]]:
    """Same for the elements; returns (element, change note) pairs."""
    notes: list[tuple[str, str]] = []
    stored = {c.element: c for c in grade.compositions}
    submitted = {c.element for c in payload}

    for element, old in stored.items():
        if element not in submitted:
            notes.append((element, change_note(f"成分 {element}", composition_text(old), None)))
            grade.compositions.remove(old)
    for c in payload:
        low, high = _dec(c.min_pct), _dec(c.max_pct)
        old_c = stored.get(c.element)
        if old_c is None:
            new_c = SteelComposition(
                element=c.element,
                min_pct=low,
                max_pct=high,
                raw_text=(c.raw_text or "").strip() or range_text(low, high),
            )
            notes.append((c.element, change_note(f"成分 {c.element}", None, new_c.raw_text)))
            grade.compositions.append(new_c)
            continue
        raw_text = typed_text(c.raw_text, old_c.raw_text)
        # The numbers count as well, not just the text: a row whose text and
        # numbers disagree can only be put right by changing the numbers to
        # what the text already says.
        if (old_c.min_pct, old_c.max_pct, old_c.raw_text) == (low, high, raw_text):
            continue
        before = composition_text(old_c)
        after = raw_text or range_text(low, high)
        if before == after:
            before, after = range_text(old_c.min_pct, old_c.max_pct), range_text(low, high)
        notes.append((c.element, change_note(f"成分 {c.element}", before, after)))
        old_c.min_pct, old_c.max_pct, old_c.raw_text = low, high, after
    return notes


def _annealing_value(column: str, typed: Any, stored: Any = None) -> str | Decimal | None:
    return typed_text(typed, stored) if column in _ANNEAL_TEXTS else _dec(typed)


def _new_annealing(a: AnnealingPayload) -> SteelAnnealing:
    # Validated: the required numbers are there and whole.
    return SteelAnnealing(**{c: _annealing_value(c, getattr(a, c)) for c in _ANNEAL_LABELS})


def _describe_annealing(a: SteelAnnealing) -> str:
    """Every value on one line, so that removed conditions can be put back
    from the change log."""
    values = {label: getattr(a, column) for column, label in _ANNEAL_LABELS.items()}
    return "、".join(f"{label} {show(value)}" for label, value in values.items() if value not in (None, ""))


def _apply_annealing(grade: SteelGrade, new: AnnealingPayload | None) -> list[tuple[str, str]]:
    """Same for the annealing conditions; returns (action, change note) pairs."""
    old = grade.annealing
    if old is None:
        if new is None:
            return []
        grade.annealing = _new_annealing(new)
        return [("新增", f"新增標準退火條件：{_describe_annealing(grade.annealing)}")]
    if new is None:
        note = f"刪除標準退火條件：{_describe_annealing(old)}"
        grade.annealing = None
        return [("刪除", note)]

    notes: list[tuple[str, str]] = []
    for column, label in _ANNEAL_LABELS.items():
        old_value = getattr(old, column)
        new_value = _annealing_value(column, getattr(new, column), old_value)
        if old_value != new_value:
            notes.append(("修改", change_note(label, old_value, new_value)))
            setattr(old, column, new_value)
    return notes


def _commit(db: Session, grade: SteelGrade, log_rows: list[_LogRow], *, acting_user: str) -> None:
    grade_id, name = grade.id, grade.name

    def on_duplicate(_problem: DbProblem) -> SaveConflictError:
        existing = db.scalar(select(SteelGrade).where(SteelGrade.name == name))
        if existing is None or existing.id == grade_id:
            # Not the name, so an element or the annealing row that somebody
            # else added to this grade a moment ago.
            return SaveConflictError(ConflictReason.stale, conflicts=[name])
        message = f"鋼種名稱「{name}」已存在"
        if existing.status == "停用":
            message += "（目前是停用狀態，需要的話可以直接把它改回使用中）"
        issue = SaveIssue(0, "", ("name",), message)
        return SaveConflictError(ConflictReason.duplicate, message, issues=[issue])

    with refusals_explained(db, _LABELS, on_duplicate=on_duplicate, stale=[name]):
        db.flush()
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
    db.refresh(grade)


def create_steel_grade(db: Session, payload: SteelGradeSaveRequest, *, acting_user: str) -> SteelGrade:
    issues = validate_payload(payload)
    if issues:
        raise SaveValidationError(issues)

    grade = SteelGrade(
        status=payload.status,
        # change_log keeps the full name; these columns are shorter.
        created_by=fit(acting_user, _max_length(SteelGrade, "created_by")),
        updated_by=fit(acting_user, _max_length(SteelGrade, "updated_by")),
    )
    _apply_basic(grade, payload)
    _apply_compositions(grade, payload.compositions)
    _apply_annealing(grade, payload.annealing)
    db.add(grade)
    _commit(db, grade, [("新增", "steel_grades", grade.name, "新增鋼種")], acting_user=acting_user)
    return grade


def update_steel_grade(
    db: Session, grade_id: int, payload: SteelGradeSaveRequest, *, acting_user: str
) -> SteelGrade:
    grade = get_steel_grade(db, grade_id)
    if payload.version is None or payload.version != grade.version:
        raise SaveConflictError(ConflictReason.stale, conflicts=[grade.name])

    issues = validate_payload(payload, grade)
    if issues:
        raise SaveValidationError(issues)

    basic_notes = _apply_basic(grade, payload)
    composition_notes = _apply_compositions(grade, payload.compositions)
    annealing_notes = _apply_annealing(grade, payload.annealing)
    # Under the name the grade has from now on; a rename is itself logged.
    log_rows: list[_LogRow] = []
    if grade.status != payload.status:
        note = change_note(_STATUS_LABEL, grade.status, payload.status)
        action = "停用" if payload.status == "停用" else "啟用"
        log_rows.append((action, "steel_grades", grade.name, note))
        grade.status = payload.status
    log_rows += [("修改", "steel_grades", grade.name, note) for note in basic_notes]
    log_rows += [("修改", "steel_compositions", f"{grade.name}|{e}", note) for e, note in composition_notes]
    log_rows += [(action, "steel_annealing", grade.name, note) for action, note in annealing_notes]
    if not log_rows:
        return grade  # nothing actually changed -- a true no-op, same as the grid engine's save

    grade.updated_by = fit(acting_user, _max_length(SteelGrade, "updated_by"))
    # Force steel_grades into this flush even when every one of the
    # reassignments above happens to be a no-op (e.g. only compositions or
    # annealing changed, and acting_user already matches updated_by) --
    # otherwise SQLAlchemy's history tracking optimises away the UPDATE
    # entirely, and version_id_col's increment along with it, even though
    # a child table genuinely changed. Confirmed by reproducing the
    # equivalent miss in services/tolerances.py before adding this.
    attributes.flag_modified(grade, "updated_by")
    _commit(db, grade, log_rows, acting_user=acting_user)
    return grade
