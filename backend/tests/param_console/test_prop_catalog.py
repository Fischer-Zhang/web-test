"""GET /api/param-console/prop-catalog: which managed defaults have been set up."""

from __future__ import annotations

from uuid import uuid4

import pytest
from sqlalchemy import text


@pytest.fixture
def catalog(legacy_db, viewer_client):
    """catalog.item(...) / catalog.link(...) store a row for the length of
    one test; catalog.load() answers {item name: item} for those."""
    db, cleanup = legacy_db
    prefix = f"Z{uuid4().hex[:5]}"
    cleanup.append(("DELETE FROM prop_items WHERE item_code LIKE :p", {"p": f"{prefix}%"}))
    cleanup.append(("DELETE FROM prop_item_links WHERE item_code LIKE :p", {"p": f"{prefix}%"}))
    cleanup.append(("DELETE FROM preset_packing_methods WHERE code LIKE :p", {"p": f"{prefix}%"}))

    class Catalog:
        code_prefix = prefix

        def __init__(self) -> None:
            self.codes: dict[str, str] = {}

        def item(self, name: str, *, managed: bool = True, active: bool = True, sort: int = 1) -> None:
            code = self.codes[name] = f"{prefix}-{len(self.codes)}"
            db.execute(
                text(
                    "INSERT INTO prop_items (item_code, attr_name, type_name, level_no, item_name,"
                    " manage_default, sort_order, is_active)"
                    " VALUES (:c, '包裝', '包裝方式', 1, :n, :m, :s, :a)"
                ),
                {"c": code, "n": name, "m": "是" if managed else "否", "s": sort, "a": int(active)},
            )
            db.commit()

        def link(self, name: str, table: str, filter_sql: str | None = None) -> None:
            db.execute(
                text(
                    "INSERT INTO prop_item_links (item_code, module_code, source_table, filter_sql)"
                    " VALUES (:c, 'any', :t, :f)"
                ),
                {"c": self.codes[name], "t": table, "f": filter_sql},
            )
            db.commit()

        def packing(self, *statuses: bool) -> None:
            for n, active in enumerate(statuses):
                db.execute(
                    text(
                        "INSERT INTO preset_packing_methods (code, method_name, is_active)"
                        " VALUES (:c, :c, :a)"
                    ),
                    {"c": f"{prefix}{n}", "a": int(active)},
                )
            db.commit()

        def load(self) -> dict[str, dict]:
            resp = viewer_client.get("/api/param-console/prop-catalog")
            assert resp.status_code == 200, resp.text
            return {i["item_name"]: i for i in resp.json() if i["item_code"].startswith(f"{prefix}-")}

    return Catalog()


def test_every_state(catalog):
    catalog.packing(True, True, False)
    mine = f"code LIKE '{catalog.code_prefix}%'"
    for name in ("built", "missing", "empty", "only-inactive", "broken"):
        catalog.item(name)
    for name in ("unmanaged", "none"):
        catalog.item(name, managed=False)
    catalog.link("built", "preset_packing_methods", mine)
    catalog.link("unmanaged", "preset_packing_methods", mine)
    catalog.link("empty", "preset_packing_methods", "code = 'nothing like it'")
    # Excel calls this one 已建置, although none of it is in use.
    catalog.link("only-inactive", "preset_packing_methods", f"{mine} AND is_active = 0")
    catalog.link("broken", "no_such_table")

    items = catalog.load()
    assert {name: i["status"] for name, i in items.items()} == {
        "built": "built",
        "missing": "missing",
        "empty": "empty",
        "only-inactive": "empty",
        "broken": "broken",
        "unmanaged": "unmanaged",
        "none": "none",
    }
    assert (items["built"]["active"], items["built"]["total"]) == (2, 3)
    assert (items["only-inactive"]["active"], items["only-inactive"]["total"]) == (0, 1)


def test_one_bad_link_does_not_take_the_page_down(catalog):
    catalog.packing(True)
    good = ("preset_packing_methods", f"code LIKE '{catalog.code_prefix}%'")
    problems = {
        # The second answer is what an account with rights on single tables gets, as on the server.
        "table": (
            "no_such_table",
            None,
            {"資料庫裡沒有這個資料表", "沒有這個資料表，或網站的資料庫帳號沒有讀取權限"},
        ),
        "column": ("preset_packing_methods", "no_such_column = 1", {"篩選條件用到不存在的欄位"}),
        "syntax": ("preset_packing_methods", "code = = 1", {"篩選條件的寫法有誤"}),
        "name": ("preset_packing_methods; DROP TABLE x", None, {"資料表名稱只能用英數與底線"}),
    }
    for name, (table, filter_sql, _) in problems.items():
        catalog.item(name)
        catalog.link(name, table, filter_sql)
        catalog.link(name, *good)
    catalog.item("fine")
    catalog.link("fine", *good)

    items = catalog.load()
    assert items["fine"]["status"] == "built"
    for name, (table, _, messages) in problems.items():
        # The other link still counts, and the bad one says what is wrong.
        assert items[name]["status"] == "broken"
        assert items[name]["active"] == 1
        bad, ok = items[name]["links"]
        assert (bad["source_table"], bad["active"]) == (table, None)
        assert bad["problem"] in messages
        assert (ok["problem"], ok["active"]) == (None, 1)


def test_filters_are_used_exactly_as_written(catalog):
    """Colons and percent signs mean something to SQLAlchemy and PyMySQL."""
    catalog.packing(True, True)
    catalog.item("colon")
    catalog.link("colon", "preset_packing_methods", f"code LIKE '{catalog.code_prefix}%' AND note <=> ':x'")
    catalog.item("comment")
    catalog.link("comment", "preset_packing_methods", f"code LIKE '{catalog.code_prefix}%' -- 100% :y")
    items = catalog.load()
    assert (items["colon"]["status"], items["colon"]["active"]) == ("empty", 0)
    assert (items["comment"]["status"], items["comment"]["active"]) == ("built", 2)


def test_steel_and_tolerance_tables_count_what_is_in_use(catalog, legacy_db):
    db, cleanup = legacy_db
    grade = f"虛構-{catalog.code_prefix}"
    cleanup.append(("DELETE FROM steel_grades WHERE name = :n", {"n": grade}))
    cleanup.append(
        (
            "DELETE FROM steel_compositions WHERE grade_id IN (SELECT id FROM steel_grades WHERE name = :n)",
            {"n": grade},
        )
    )
    db.execute(
        text(
            "INSERT INTO steel_grades (standard, category, name, status, created_by, updated_by)"
            " VALUES ('測試', '測試', :n, '停用', 't', 't')"
        ),
        {"n": grade},
    )
    db.execute(
        text(
            "INSERT INTO steel_compositions (grade_id, element, raw_text)"
            " SELECT id, 'Zz', '1' FROM steel_grades WHERE name = :n"
        ),
        {"n": grade},
    )
    db.commit()
    catalog.item("composition")
    catalog.link("composition", "steel_compositions", "element = 'Zz'")
    catalog.item("tolerance")
    catalog.link("tolerance", "tolerance_values")

    items = catalog.load()
    # The grade it belongs to is no longer in use.
    assert (items["composition"]["active"], items["composition"]["total"]) == (0, 1)
    # Tolerances have no such status: every row counts.
    assert items["tolerance"]["active"] == items["tolerance"]["total"] > 0


def test_only_items_in_use_in_tree_order(catalog):
    catalog.item("b", sort=20)
    catalog.item("a", sort=30)
    catalog.item("c", sort=10)
    catalog.item("off", active=False)
    assert list(catalog.load()) == ["c", "b", "a"]


def test_needs_a_login(client):
    assert client.get("/api/param-console/prop-catalog").status_code == 401
