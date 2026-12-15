from __future__ import annotations

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.schemas.overview import OverviewPage, OverviewRow

_COLUMNS = """
    item_key, status, category, subcategory, target, item,
    range_text, value_text, unit, source_table, source_id, updated_by, updated_at
"""

# Mirrors VBA SteelConsole.Overview_Search's search: one keyword matched
# against the columns most likely to contain what someone is looking for.
_SEARCH_EXPR = "CONCAT_WS(' ', item_key, target, item, subcategory, range_text, value_text)"

# category/source_id/sort_no/item_key: the view itself already carries a
# `sort_no` column that encodes the old VBA ORDER BY FIELD(subcategory, ...)
# logic per branch (see db/business-rules.md section 5 and the view
# definition in db/schema_reference.sql) -- no need to reproduce that FIELD()
# expression here.
_ORDER_BY = "category, source_id, sort_no, item_key"


def search_overview(db: Session, *, keyword: str = "", page: int = 1, page_size: int = 50) -> OverviewPage:
    page = max(page, 1)
    page_size = min(max(page_size, 1), 200)
    offset = (page - 1) * page_size

    where_clause = ""
    params: dict[str, object] = {}
    if keyword:
        where_clause = f"WHERE {_SEARCH_EXPR} LIKE :kw"
        params["kw"] = f"%{keyword}%"

    total = db.execute(text(f"SELECT COUNT(*) FROM v_param_overview {where_clause}"), params).scalar_one()

    rows = (
        db.execute(
            text(
                f"SELECT {_COLUMNS} FROM v_param_overview {where_clause} "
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
