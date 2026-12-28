from __future__ import annotations

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.features.param_console.constants import APP_MANAGED_TABLES
from app.features.param_console.schemas.dashboard import DashboardStats


def _quoted_list(values: tuple[str, ...]) -> str:
    return ",".join(f"'{v}'" for v in values)


def get_dashboard_stats(db: Session) -> DashboardStats:
    # table_name IN (...) below is built from a fixed internal constant
    # (APP_MANAGED_TABLES), never from user input, so interpolating it
    # directly into the SQL string is safe -- same trust boundary as the VBA
    # original's Reg_LogTablesSql() helper, which does the same thing.
    tables_sql = _quoted_list(APP_MANAGED_TABLES)
    row = db.execute(
        text(
            f"""
            SELECT
              (SELECT COUNT(*) FROM steel_grades) AS total_grades,
              (SELECT COUNT(*) FROM steel_grades WHERE status = '使用中') AS active_grades,
              (SELECT COUNT(*) FROM tolerance_segments) AS tolerance_segments,
              (SELECT COUNT(*) FROM change_log
                 WHERE changed_at >= CURDATE() AND table_name IN ({tables_sql})) AS changes_today,
              (SELECT COUNT(*) FROM steel_grades g
                 JOIN steel_annealing a ON a.grade_id = g.id
                 WHERE g.status = '使用中')
              + (SELECT COUNT(*) FROM anneal_preset_custom WHERE is_active = 1)
                AS active_anneal_conditions
            """
        )
    ).mappings().one()
    return DashboardStats(**row)
