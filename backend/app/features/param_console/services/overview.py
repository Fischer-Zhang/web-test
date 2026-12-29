from __future__ import annotations

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.features.param_console.schemas.overview import OverviewPage, OverviewRow
from app.features.param_console.services.like import match_all_words

_COLUMNS = """
    item_key, status, category, subcategory, target, item,
    range_text, value_text, unit, source_table, source_id, updated_by, updated_at
"""

_FORMING_LOW, _FORMING_HIGH = (
    f"TRIM(TRAILING '.' FROM TRIM(TRAILING '0' FROM a.forming_hardness_{end}))" for end in ("min", "max")
)

# v_param_overview dates from Excel, and changing it takes root on every
# database. So what this page has beyond it is added here: the hardness after
# forming. 退火後硬度 is the view's name for the other one, from before there
# were two kinds (db/business-rules.md section 6.1).
_ROWS = f"""(
    SELECT item_key, status, category,
           IF(subcategory = '退火後硬度', '熱處理硬度', subcategory) AS subcategory,
           target, item, range_text, value_text, unit, source_table, source_id, sort_no,
           updated_by, updated_at
      FROM v_param_overview
    UNION ALL
    SELECT g.name, g.status, '材質', '成型加工硬度', g.name, a.forming_hardness_unit, NULL,
           CASE WHEN a.forming_hardness_min IS NULL THEN CONCAT('≤', {_FORMING_HIGH})
                WHEN a.forming_hardness_max IS NULL THEN CONCAT('≥', {_FORMING_LOW})
                ELSE CONCAT({_FORMING_LOW}, '–', {_FORMING_HIGH}) END,
           a.forming_hardness_unit, 'steel_annealing', g.id, 4, g.updated_by, g.updated_at
      FROM steel_grades g JOIN steel_annealing a ON a.grade_id = g.id
     WHERE a.forming_hardness_min IS NOT NULL OR a.forming_hardness_max IS NOT NULL
) AS overview"""

# What VBA SteelConsole.Overview_Search looks in. (Excel takes the keyword as
# one piece; here every word of it has to appear, in any order.)
_SEARCH_EXPR = "CONCAT_WS(' ', item_key, target, item, subcategory, range_text, value_text)"

# category/source_id/sort_no/item_key: the view itself already carries a
# `sort_no` column that encodes the old VBA ORDER BY FIELD(subcategory, ...)
# logic per branch (see db/business-rules.md section 5 and the view
# definition in db/schema_reference.sql) -- no need to reproduce that FIELD()
# expression here.
_ORDER_BY = "category, source_id, sort_no, item_key"


# The view has a status per source: 啟用/停用, and 使用中/停用 for steel grades.
_IN_USE = "status IN ('啟用', '使用中')"


def search_overview(
    db: Session,
    *,
    keyword: str = "",
    category: str = "",
    include_inactive: bool = False,
    page: int = 1,
    page_size: int = 50,
) -> OverviewPage:
    page = max(page, 1)
    page_size = min(max(page_size, 1), 200)
    offset = (page - 1) * page_size

    params: dict[str, object] = {}
    conditions = match_all_words(_SEARCH_EXPR, keyword, params)
    if category:
        conditions.append("category = :category")
        params["category"] = category
    if not include_inactive:
        conditions.append(_IN_USE)
    where_clause = f"WHERE {' AND '.join(conditions)}" if conditions else ""

    total = db.execute(text(f"SELECT COUNT(*) FROM {_ROWS} {where_clause}"), params).scalar_one()

    rows = (
        db.execute(
            text(
                f"SELECT {_COLUMNS} FROM {_ROWS} {where_clause} "
                f"ORDER BY {_ORDER_BY} LIMIT :limit OFFSET :offset"
            ),
            {**params, "limit": page_size, "offset": offset},
        )
        .mappings()
        .all()
    )

    return OverviewPage(
        items=[OverviewRow(**row) for row in rows],
        total=total,
        page=page,
        page_size=page_size,
    )
