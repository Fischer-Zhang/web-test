"""Annealing spec report, port of VBA HeatTreat.Report_Build: standard and
custom annealing conditions listed side by side (db/business-rules.md §1
calls the two source tables out as a pair; the plan's Report_Build note
says "標準+客製條件並列"). Read-only, no write path at all.
"""

from __future__ import annotations

from decimal import Decimal

from sqlalchemy import and_, select, text
from sqlalchemy.orm import Session

from app.features.param_console.models import SteelAnnealing, SteelComposition, SteelGrade
from app.features.param_console.schemas.anneal_report import CustomAnnealRow, StandardAnnealRow
from app.features.param_console.services.grid_engine.config import load_grid_spec
from app.features.param_console.services.grid_engine.logic import compute_record_key
from app.features.param_console.services.grid_engine.service import list_grids
from app.features.param_console.services.steel_grades import composition_text

_CUSTOM_GRID = "anneal_cus"


def _number(value: Decimal | None) -> float | None:
    return None if value is None else float(value)


def _standard_rows(db: Session) -> list[StandardAnnealRow]:
    stmt = (
        select(SteelGrade, SteelAnnealing, SteelComposition)
        .join(SteelAnnealing, SteelAnnealing.grade_id == SteelGrade.id)
        .outerjoin(
            SteelComposition,
            and_(SteelComposition.grade_id == SteelGrade.id, SteelComposition.element == "C"),
        )
        .where(SteelGrade.status == "使用中")
        .order_by(SteelGrade.name)
    )
    rows = []
    for grade, annealing, carbon in db.execute(stmt):
        rows.append(
            StandardAnnealRow(
                grade_id=grade.id,
                grade_name=grade.name,
                standard=grade.standard,
                category=grade.category,
                carbon=composition_text(carbon) if carbon is not None else None,
                anneal_type=annealing.anneal_type,
                hold_temp=annealing.hold_temp,
                hold_hours=_number(annealing.hold_hours),
                heat_rate=annealing.heat_rate,
                heat_hours=_number(annealing.heat_hours),
                cool_rate=annealing.cool_rate,
                cool_to_temp=annealing.cool_to_temp,
                cool_hours=_number(annealing.cool_hours),
                heat_treat_hardness_min=_number(annealing.heat_treat_hardness_min),
                heat_treat_hardness_max=_number(annealing.heat_treat_hardness_max),
                heat_treat_hardness_center=_number(annealing.heat_treat_hardness_center),
                heat_treat_hardness_unit=annealing.heat_treat_hardness_unit,
                forming_hardness_min=_number(annealing.forming_hardness_min),
                forming_hardness_max=_number(annealing.forming_hardness_max),
                forming_hardness_unit=annealing.forming_hardness_unit,
            )
        )
    return rows


def _custom_rows(db: Session) -> list[CustomAnnealRow]:
    rows = db.execute(
        text(
            "SELECT customer_product, model_category, steel_grade, size_min_mm, size_max_mm, "
            "anneal_pass_no, soak_temp, soak_hours, hardness_min, hardness_max, hardness_target "
            "FROM anneal_preset_custom WHERE is_active = 1 "
            "ORDER BY customer_product, model_category, steel_grade, size_max_mm, size_min_mm, anneal_pass_no"
        )
    ).mappings()
    has_page = any(grid["grid_code"] == _CUSTOM_GRID for grid in list_grids(db))
    spec = load_grid_spec(db, _CUSTOM_GRID) if has_page else None
    return [
        CustomAnnealRow(
            record_key=compute_record_key(spec, dict(r)) if spec else None,
            customer_product=r["customer_product"],
            model_category=r["model_category"],
            steel_grade=r["steel_grade"],
            size_min_mm=float(r["size_min_mm"]) if r["size_min_mm"] is not None else None,
            size_max_mm=float(r["size_max_mm"]),
            anneal_pass_no=r["anneal_pass_no"],
            soak_temp=float(r["soak_temp"]),
            soak_hours=float(r["soak_hours"]),
            hardness_min=float(r["hardness_min"]),
            hardness_max=float(r["hardness_max"]),
            hardness_target=float(r["hardness_target"]) if r["hardness_target"] is not None else None,
        )
        for r in rows
    ]


def build_anneal_report(db: Session) -> tuple[list[StandardAnnealRow], list[CustomAnnealRow]]:
    return _standard_rows(db), _custom_rows(db)
