"""Steel grade list/create/update -- a bespoke (not grid-engine-driven) form
covering steel_grades + its nested steel_compositions + steel_annealing,
port of VBA SteelConsole.Grade_Save (db/business-rules.md §8).

Concurrency: steel_grades.version is this table's own optimistic-lock mode
(db/business-rules.md §3, mode 1), distinct from the grid engine's
old-value-match mode. SQLAlchemy's version_id_col (see app/models/legacy.py)
makes the ORM itself raise StaleDataError when an UPDATE's version-matching
WHERE clause hits zero rows -- caught below and converted into the same
SteelGradeConflictError shape a version mismatch detected up front produces.
The version lock is made to cover the *whole* aggregate (compositions and
annealing included, not just steel_grades' own columns) by always stamping
`updated_by` when anything in the aggregate changed, so even a
compositions-only edit still bumps steel_grades.version.
"""

from __future__ import annotations

from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, attributes
from sqlalchemy.orm.exc import StaleDataError

from app.models.legacy import SteelAnnealing, SteelComposition, SteelGrade
from app.schemas.steel_grade import AnnealingPayload, CompositionPayload, SteelGradeSaveRequest
from app.services.change_log import write_log

STATUS_VALUES = ("使用中", "停用")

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
_ANNEAL_INT_FIELD_LABELS = {
    "ac1_temp": "AC1溫度",
    "hold_temp": "保溫溫度",
    "heat_rate": "升溫速率",
    "cool_rate": "爐冷速率",
    "cool_to_temp": "爐冷至溫度",
}
_ANNEAL_DECIMAL_FIELD_LABELS = {
    "hold_hours": "保溫時數",
    "hrb_min": "HRB下限",
    "hrb_max": "HRB上限",
}


class SteelGradeNotFoundError(Exception):
    pass


class SteelGradeValidationError(Exception):
    def __init__(self, errors: list[str]) -> None:
        super().__init__("; ".join(errors))
        self.errors = errors


class SteelGradeConflictError(Exception):
    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


def _dec(value: float | None) -> Decimal | None:
    return None if value is None else Decimal(str(value))


def _num_equal(a: object, b: object) -> bool:
    if a is None or b is None:
        return a is b
    return Decimal(str(a)) == Decimal(str(b))


def validate_payload(payload: SteelGradeSaveRequest) -> list[str]:
    """Port of SteelConsole.Grade_Save's cross-field checks."""
    errors: list[str] = []

    if not payload.standard.strip():
        errors.append("‧國籍規格 不可空白")
    if not payload.category.strip():
        errors.append("‧類別 不可空白")
    if not payload.name.strip():
        errors.append("‧鋼種名稱 不可空白")
    if payload.status not in STATUS_VALUES:
        errors.append("‧使用狀態 只能是使用中或停用")

    if not payload.compositions:
        errors.append("‧化學成分：至少要填一個元素")
    seen_elements: set[str] = set()
    for comp in payload.compositions:
        if comp.element in seen_elements:
            errors.append(f"‧化學成分：元素「{comp.element}」重複")
        seen_elements.add(comp.element)
        for pct, bound_label in ((comp.min_pct, "下限"), (comp.max_pct, "上限")):
            if pct is not None and not (0 <= pct <= 100):
                errors.append(f"‧化學成分：「{comp.element}」含量{bound_label}必須介於 0–100")
        if comp.min_pct is not None and comp.max_pct is not None and comp.min_pct > comp.max_pct:
            errors.append(f"‧化學成分：「{comp.element}」含量下限不可大於上限")

    if payload.annealing:
        a = payload.annealing
        if a.heat_rate <= 0:
            errors.append("‧升溫速率 必須大於 0")
        if a.cool_rate <= 0:
            errors.append("‧爐冷速率 必須大於 0")
        if a.cool_to_temp >= a.hold_temp:
            errors.append("‧爐冷至溫度 必須低於保溫溫度")
        if a.hrb_min is not None and a.hrb_max is not None and a.hrb_min > a.hrb_max:
            errors.append("‧HRB下限 不可大於 HRB上限")

    return errors


def list_steel_grades(
    db: Session, *, keyword: str | None = None, status: str | None = None
) -> list[SteelGrade]:
    stmt = select(SteelGrade)
    if keyword:
        like = f"%{keyword}%"
        stmt = stmt.where(
            SteelGrade.name.like(like) | SteelGrade.standard.like(like) | SteelGrade.category.like(like)
        )
    if status:
        stmt = stmt.where(SteelGrade.status == status)
    return list(db.scalars(stmt.order_by(SteelGrade.name)).all())


def get_steel_grade(db: Session, grade_id: int) -> SteelGrade:
    grade = db.get(SteelGrade, grade_id)
    if grade is None:
        raise SteelGradeNotFoundError()
    return grade


def _new_annealing(a: AnnealingPayload) -> SteelAnnealing:
    return SteelAnnealing(
        ac1_temp=a.ac1_temp,
        anneal_type=a.anneal_type,
        hold_temp=a.hold_temp,
        hold_hours=_dec(a.hold_hours),
        heat_rate=a.heat_rate,
        cool_rate=a.cool_rate,
        cool_to_temp=a.cool_to_temp,
        hrb_min=_dec(a.hrb_min),
        hrb_max=_dec(a.hrb_max),
    )


def _new_composition(c: CompositionPayload) -> SteelComposition:
    return SteelComposition(
        element=c.element, min_pct=_dec(c.min_pct), max_pct=_dec(c.max_pct), raw_text=c.raw_text
    )


def create_steel_grade(db: Session, payload: SteelGradeSaveRequest, *, acting_user: str) -> SteelGrade:
    errors = validate_payload(payload)
    if errors:
        raise SteelGradeValidationError(errors)

    grade = SteelGrade(
        code=payload.code,
        standard=payload.standard,
        category=payload.category,
        subcategory=payload.subcategory,
        name=payload.name,
        short_name=payload.short_name,
        other_elements=payload.other_elements,
        characteristics=payload.characteristics,
        remarks=payload.remarks,
        status=payload.status,
        created_by=acting_user,
        updated_by=acting_user,
    )
    grade.compositions = [_new_composition(c) for c in payload.compositions]
    if payload.annealing:
        grade.annealing = _new_annealing(payload.annealing)

    db.add(grade)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise SteelGradeConflictError(f"鋼種名稱「{payload.name}」已存在") from None

    write_log(
        db,
        action_type="新增",
        table_name="steel_grades",
        record_key=grade.name,
        changed_by=acting_user,
        change_note="新增鋼種",
    )
    db.commit()
    db.refresh(grade)
    return grade


def _diff_composition(old: list[SteelComposition], new: list[CompositionPayload]) -> str | None:
    old_by_element = {c.element: c for c in old}
    new_by_element = {c.element: c for c in new}
    parts: list[str] = []
    for element in sorted(old_by_element.keys() - new_by_element.keys()):
        parts.append(f"移除 {element}")
    for element in sorted(new_by_element.keys() - old_by_element.keys()):
        parts.append(f"新增 {element}")
    for element in sorted(old_by_element.keys() & new_by_element.keys()):
        old_c, new_c = old_by_element[element], new_by_element[element]
        if (old_c.raw_text or "") != (new_c.raw_text or ""):
            parts.append(f"{element} {old_c.raw_text or ''}->{new_c.raw_text or ''}")
    return "化學成分：" + "、".join(parts) if parts else None


def _diff_and_apply_annealing(grade: SteelGrade, new: AnnealingPayload | None) -> list[str]:
    old = grade.annealing
    notes: list[str] = []

    if old is None and new is not None:
        grade.annealing = _new_annealing(new)
        return ["新增標準退火條件"]
    if old is not None and new is None:
        grade.annealing = None
        return ["移除標準退火條件"]
    if old is None or new is None:
        return notes

    for field_name, label in _ANNEAL_INT_FIELD_LABELS.items():
        old_value, new_value = getattr(old, field_name), getattr(new, field_name)
        if not _num_equal(old_value, new_value):
            notes.append(f"{label} 原值 {old_value}->{new_value}")
            setattr(old, field_name, new_value)
    for field_name, label in _ANNEAL_DECIMAL_FIELD_LABELS.items():
        old_value, new_value = getattr(old, field_name), getattr(new, field_name)
        if not _num_equal(old_value, new_value):
            notes.append(f"{label} 原值 {old_value}->{new_value}")
            setattr(old, field_name, _dec(new_value))
    if (old.anneal_type or "") != (new.anneal_type or ""):
        notes.append(f"退火型式 原值 {old.anneal_type or ''}->{new.anneal_type or ''}")
        old.anneal_type = new.anneal_type
    return notes


def update_steel_grade(
    db: Session, grade_id: int, payload: SteelGradeSaveRequest, *, acting_user: str
) -> SteelGrade:
    grade = db.get(SteelGrade, grade_id)
    if grade is None:
        raise SteelGradeNotFoundError()
    if payload.version is None or payload.version != grade.version:
        raise SteelGradeConflictError("這筆資料已被其他人修改，請重新整理後再試")

    errors = validate_payload(payload)
    if errors:
        raise SteelGradeValidationError(errors)

    notes: list[str] = []

    for field_name, label in _BASIC_FIELD_LABELS.items():
        old_value, new_value = getattr(grade, field_name), getattr(payload, field_name)
        if old_value != new_value:
            notes.append(f"{label} 原值 {old_value or ''}->{new_value or ''}")

    status_note: str | None = None
    if grade.status != payload.status:
        status_note = f"使用狀態 原值 {grade.status}->{payload.status}"

    comp_note = _diff_composition(list(grade.compositions), payload.compositions)
    anneal_notes = _diff_and_apply_annealing(grade, payload.annealing)

    if not notes and not status_note and not comp_note and not anneal_notes:
        return grade  # nothing actually changed -- a true no-op, same as the grid engine's save

    for field_name in _BASIC_FIELD_LABELS:
        setattr(grade, field_name, getattr(payload, field_name))
    new_status = payload.status
    grade.status = new_status
    grade.compositions = [_new_composition(c) for c in payload.compositions]
    grade.updated_by = acting_user
    # Force steel_grades into this flush even when every one of the
    # reassignments above happens to be a no-op (e.g. only compositions or
    # annealing changed, and acting_user already matches updated_by) --
    # otherwise SQLAlchemy's history tracking optimises away the UPDATE
    # entirely, and version_id_col's increment along with it, even though
    # a child table genuinely changed. Confirmed by reproducing the
    # equivalent miss in app/services/tolerances.py before adding this.
    attributes.flag_modified(grade, "updated_by")

    try:
        db.flush()
    except StaleDataError:
        db.rollback()
        raise SteelGradeConflictError("這筆資料已被其他人修改，請重新整理後再試") from None
    except IntegrityError:
        db.rollback()
        raise SteelGradeConflictError(f"鋼種名稱「{payload.name}」已存在") from None

    if status_note:
        action = "停用" if new_status == "停用" else "啟用"
        write_log(
            db,
            action_type=action,
            table_name="steel_grades",
            record_key=grade.name,
            changed_by=acting_user,
            change_note=status_note,
        )
    for note in (*notes, *([comp_note] if comp_note else []), *anneal_notes):
        write_log(
            db,
            action_type="修改",
            table_name="steel_grades",
            record_key=grade.name,
            changed_by=acting_user,
            change_note=note,
        )

    db.commit()
    db.refresh(grade)
    return grade
