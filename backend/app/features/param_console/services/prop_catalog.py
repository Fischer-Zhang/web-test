"""管理項目: every property item in use, and whether the defaults it calls for
have been set up. Which table holds an item's defaults is configuration
(prop_item_links, written by the database administrator), so the states here
are always counted, never stored.

Port of VBA PropCatalog's CatalogSql/LoadLinks/Catalog_Build, with two
differences on purpose (see db/business-rules.md §17): only rows in use count
as 已建置, and "has a page but no data" is a state of its own instead of being
lumped together with 未建置.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable, Sequence

from sqlalchemy import bindparam, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from app.features.param_console.schemas.prop_catalog import CatalogItem, CatalogLink, CatalogStatus
from app.features.param_console.services.grid_engine.config import valid_ident
from app.services.db_errors import error_code, is_unreachable

# Top level in the order of the types, everything below it by sort_order. The
# page puts each item under its parent and keeps this order among siblings.
_ITEMS_SQL = """
SELECT item_code, parent_code, level_no, attr_name, type_name, item_name, short_name,
       manage_quality = '是' AS manages_quality, manage_default = '是' AS manages_default,
       mgmt_level, default_group, note
FROM prop_items
WHERE is_active = 1
ORDER BY type_code IS NULL, type_code, sort_order, item_code
"""

_ACTIVE_GRADES = "SELECT id FROM steel_grades WHERE status = '使用中'"
# Tables that say "in use" some other way than with an is_active column.
_ACTIVE_CONDITIONS = {
    "steel_grades": "status = '使用中'",
    "steel_compositions": f"grade_id IN ({_ACTIVE_GRADES})",
    "steel_annealing": f"grade_id IN ({_ACTIVE_GRADES})",
}

_LINK_PROBLEMS = {
    1146: "資料庫裡沒有這個資料表",
    1054: "篩選條件用到不存在的欄位",
    1064: "篩選條件的寫法有誤",
    # The website's account has rights on single tables only. MySQL then gives this
    # same answer for a table that doesn't exist, without saying which it is.
    1142: "沒有這個資料表，或網站的資料庫帳號沒有讀取權限",
    1143: "網站的資料庫帳號沒有讀取權限",
}


def list_catalog(db: Session) -> list[CatalogItem]:
    links = _load_links(db)
    items = []
    for row in db.execute(text(_ITEMS_SQL)).mappings():
        item_links = links.get(row["item_code"], [])
        active = sum(link.active or 0 for link in item_links)
        items.append(
            CatalogItem(
                **row,
                status=_status(bool(row["manages_default"]), item_links, active),
                active=active,
                total=sum(link.total or 0 for link in item_links),
                links=item_links,
            )
        )
    return items


def _status(managed: bool, links: Sequence[CatalogLink], active: int) -> CatalogStatus:
    # One bad link is enough: the number next to it can't be trusted, and
    # somebody has to correct the configuration.
    if any(link.problem for link in links):
        return CatalogStatus.broken
    if managed:
        if not links:
            return CatalogStatus.missing
        return CatalogStatus.built if active else CatalogStatus.empty
    return CatalogStatus.unmanaged if active else CatalogStatus.none


def _load_links(db: Session) -> dict[str, list[CatalogLink]]:
    rows = db.execute(
        text(
            "SELECT item_code, source_table, filter_sql FROM prop_item_links "
            "ORDER BY item_code, sort_order, id"
        )
    ).all()
    flagged = _tables_with_active_flag(db, {table for _, table, _ in rows})
    # Several items often point at the same rows; count those once.
    counted: dict[tuple[str, str], CatalogLink] = {}
    links: dict[str, list[CatalogLink]] = defaultdict(list)
    for item_code, table, filter_sql in rows:
        key = (table, (filter_sql or "").strip())
        if key not in counted:
            condition = _ACTIVE_CONDITIONS.get(table, "is_active = 1" if table in flagged else "TRUE")
            counted[key] = _count(db, *key, condition)
        links[item_code].append(counted[key])
    return links


def _tables_with_active_flag(db: Session, tables: Iterable[str]) -> set[str]:
    names = sorted(tables)
    if not names:
        return set()
    query = text(
        "SELECT TABLE_NAME FROM information_schema.COLUMNS WHERE TABLE_SCHEMA = DATABASE() "
        "AND COLUMN_NAME = 'is_active' AND TABLE_NAME IN :names"
    ).bindparams(bindparam("names", expanding=True))
    return set(db.scalars(query, {"names": names}))


def _count(db: Session, table: str, filter_sql: str, active_condition: str) -> CatalogLink:
    """Both names go into the SQL as they are. The table name is checked; the
    filter is free SQL by design, and trusted for the same reason
    console_fields.select_expr is: this app can only read that table, so
    whoever writes it already has the database itself."""
    if not valid_ident(table):
        return CatalogLink(
            source_table=table, active=None, total=None, problem="資料表名稱只能用英數與底線"
        )
    sql = (
        f"SELECT COUNT(*), COALESCE(SUM(CASE WHEN {active_condition} THEN 1 ELSE 0 END), 0) FROM `{table}`"
        # On a line of its own, so that a comment at its end can't swallow the bracket.
        + (f" WHERE (\n{filter_sql}\n)" if filter_sql else "")
    )
    try:
        # text() would take ":x" inside the filter for a parameter.
        total, active = db.execute(text(sql.replace(":", "\\:"))).one()
    except DBAPIError as exc:
        if is_unreachable(exc):
            raise
        code = error_code(exc)
        problem = _LINK_PROBLEMS.get(code or 0, f"無法讀取（資料庫錯誤 {code}）")
        return CatalogLink(source_table=table, active=None, total=None, problem=problem)
    return CatalogLink(source_table=table, active=int(active), total=int(total), problem=None)
