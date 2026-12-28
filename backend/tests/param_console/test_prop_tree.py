"""性質項目: the rules that keep the tree in one piece (grid_engine/tree.py)."""

from __future__ import annotations

import threading
from uuid import uuid4

import pytest
from sqlalchemy import text

from app.db.session import SessionLocal
from app.features.param_console.schemas.grid import GridSaveRow
from app.features.param_console.services.grid_engine.service import save_rows
from app.services.save_errors import SaveConflictError, SaveValidationError
from tests.param_console.grid_helpers import edit_of, new_row, rows_of, save


@pytest.fixture
def branch(legacy_db):
    """A prefix for item codes; everything stored under it is removed again."""
    db, cleanup = legacy_db
    prefix = f"Z{uuid4().hex[:5]}"
    last_log_id = db.execute(text("SELECT COALESCE(MAX(id), 0) FROM change_log")).scalar_one()
    db.commit()
    cleanup.append(("DELETE FROM prop_items WHERE item_code LIKE :p", {"p": f"{prefix}%"}))
    cleanup.append(("DELETE FROM change_log WHERE id > :last", {"last": last_log_id}))
    return prefix


def _item(client, code: str, *, parent: str = "", level: int = 1, **values):
    base = {
        "item_code": code,
        "parent_code": parent,
        "level_no": str(level),
        "attr_name": "管理",
        "type_name": "管理作業",
        "item_name": f"項目 {code}",
        "manage_quality": "否",
        "manage_default": "否",
        "sort_order": "900",
    }
    return new_row(client, "prop_items", **{**base, **values})


def _loaded(client, code: str):
    return next(r for r in rows_of(client, "prop_items") if r["item_code"] == code)


def _switch(client, code: str, status: str):
    return edit_of(client, "prop_items", _loaded(client, code), is_active=status)


def _issues(resp):
    assert resp.status_code == 422, resp.text
    return [(i["row"], tuple(i["columns"]), i["message"]) for i in resp.json()["detail"]["issues"]]


def test_a_whole_new_branch_can_be_added_at_once(editor_client, branch):
    a, b, c = (f"{branch}-{n}" for n in (1, 2, 3))
    resp = save(
        editor_client,
        "prop_items",
        # The child before its parent: the order of the rows doesn't matter.
        _item(editor_client, c, parent=b, level=3),
        _item(editor_client, b, parent=a, level=2),
        _item(editor_client, a),
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["inserted"] == 3


@pytest.mark.parametrize(
    ("values", "columns", "message"),
    [
        ({"parent": "{p}-99", "level": 2}, ("parent_code",), "找不到上層「{p}-99」"),
        ({"parent": "{p}-2", "level": 2}, ("parent_code",), "「上層代碼」不可以是自己"),
        ({"parent": "{p}-1", "level": 3}, ("level_no",), "上層「{p}-1 項目 {p}-1」是第 1 層，層級必須是 2"),
        ({"parent": "{p}-1", "level": 1}, ("level_no",), "上層「{p}-1 項目 {p}-1」是第 1 層，層級必須是 2"),
        ({"level": 2}, ("level_no", "parent_code"), "沒有填「上層代碼」的話，層級必須是 1"),
        (
            {"parent": "{p}-1", "level": 2, "attr_name": "包裝"},
            ("attr_name",),
            "「屬性」必須和上層「{p}-1 項目 {p}-1」一樣是「管理」",
        ),
        (
            {"parent": "{p}-1", "level": 2, "type_name": "包裝方式"},
            ("type_name",),
            "「類型」必須和上層「{p}-1 項目 {p}-1」一樣是「管理作業」",
        ),
    ],
)
def test_a_new_item_must_fit_under_its_parent(editor_client, branch, values, columns, message):
    assert save(editor_client, "prop_items", _item(editor_client, f"{branch}-1")).status_code == 200

    values = {k: v.replace("{p}", branch) if isinstance(v, str) else v for k, v in values.items()}
    resp = save(editor_client, "prop_items", _item(editor_client, f"{branch}-2", **values))
    assert _issues(resp) == [(0, columns, message.replace("{p}", branch))]
    assert not any(r["item_code"] == f"{branch}-2" for r in rows_of(editor_client, "prop_items"))


def test_a_parent_code_in_other_letter_case_is_corrected_not_accepted(editor_client, branch):
    """The database finds it either way, the tree on the page does not."""
    assert save(editor_client, "prop_items", _item(editor_client, f"{branch}-1")).status_code == 200
    lower = f"{branch}-1".lower()
    resp = save(editor_client, "prop_items", _item(editor_client, f"{branch}-2", parent=lower, level=2))
    assert _issues(resp) == [(0, ("parent_code",), f"「上層代碼」要寫成「{branch}-1」（大小寫要相同）")]


def test_spaces_typed_around_the_codes_do_not_matter(editor_client, branch):
    assert save(editor_client, "prop_items", _item(editor_client, f" {branch}-1 ")).status_code == 200
    child = _item(editor_client, f"{branch}-2 ", parent=f" {branch}-1", level=2)
    assert save(editor_client, "prop_items", child).status_code == 200


def test_an_item_cannot_be_switched_off_above_ones_still_in_use(editor_client, branch):
    a, b, c = (f"{branch}-{n}" for n in (1, 2, 3))
    rows = [
        _item(editor_client, a),
        _item(editor_client, b, parent=a, level=2),
        _item(editor_client, c, parent=b, level=3),
    ]
    assert save(editor_client, "prop_items", *rows).status_code == 200

    resp = save(editor_client, "prop_items", _switch(editor_client, a, "停用"))
    assert _issues(resp) == [
        (0, ("is_active",), f"底下還有 1 個啟用中的項目（{b} 項目 {b}），要一起停用")
    ]
    # Everything below it in the same save is fine, in whatever order.
    off = [_switch(editor_client, code, "停用") for code in (a, c, b)]
    assert save(editor_client, "prop_items", *off).status_code == 200

    # ...and coming back works the same way, from the top.
    resp = save(editor_client, "prop_items", _switch(editor_client, b, "啟用"))
    assert _issues(resp) == [(0, ("is_active",), f"上層「{a} 項目 {a}」是停用狀態，要一起啟用")]
    on = [_switch(editor_client, code, "啟用") for code in (b, a)]
    assert save(editor_client, "prop_items", *on).status_code == 200


def test_problems_excel_left_behind_do_not_block_other_edits(editor_client, legacy_db, branch):
    """Nothing in the database or in Excel enforces these rules, and the page
    can't change where an existing item hangs."""
    db, _ = legacy_db
    a, b = f"{branch}-1", f"{branch}-2"
    db.execute(
        text(
            "INSERT INTO prop_items"
            " (item_code, attr_name, type_name, level_no, item_name, parent_code, is_active)"
            " VALUES (:a, '管理', '管理作業', 1, '停用的上層', NULL, 0),"
            " (:b, '包裝', '包裝方式', 5, '下層', :a, 1)"
        ),
        {"a": a, "b": b},
    )
    db.commit()
    renamed = edit_of(editor_client, "prop_items", _loaded(editor_client, b), item_name="改名")
    assert save(editor_client, "prop_items", renamed).status_code == 200
    # Wrong level and type for its parent, but that can't stop it from being
    # switched off and on again.
    assert save(editor_client, "prop_items", _switch(editor_client, b, "停用")).status_code == 200
    on = [_switch(editor_client, code, "啟用") for code in (a, b)]
    assert save(editor_client, "prop_items", *on).status_code == 200


def test_adding_a_child_while_its_parent_is_switched_off_cannot_both_win(legacy_db, branch):
    db, _ = legacy_db
    values = {"attr_name": "管理", "type_name": "管理作業", "manage_quality": "否", "manage_default": "否"}
    for n in range(4):
        parent, child = f"{branch}-{n}", f"{branch}-{n}c"
        db.execute(
            text(
                "INSERT INTO prop_items (item_code, attr_name, type_name, level_no, item_name, sort_order)"
                " VALUES (:c, '管理', '管理作業', 1, '上層', 900)"
            ),
            {"c": parent},
        )
        db.commit()
        old = {**values, "item_code": parent, "item_name": "上層", "sort_order": 900, "is_active": "啟用"}
        switch_off = GridSaveRow(is_new=False, values={**old, "is_active": "停用"}, snapshot=old)
        add = GridSaveRow(
            is_new=True,
            values={
                **values,
                "item_code": child,
                "parent_code": parent,
                "level_no": 2,
                "item_name": "下層",
                "sort_order": 901,
                "is_active": "啟用",
            },
        )
        barrier = threading.Barrier(2)
        outcomes: dict[str, str] = {}

        def attempt(name: str, row: GridSaveRow, barrier=barrier, outcomes=outcomes) -> None:
            with SessionLocal() as own:
                barrier.wait(timeout=5)
                try:
                    save_rows(own, "prop_items", [row], acting_user=name)
                    outcomes[name] = "saved"
                except (SaveValidationError, SaveConflictError) as exc:
                    outcomes[name] = type(exc).__name__
                except Exception as exc:  # surfaced by the assertion below
                    outcomes[name] = f"unexpected {exc!r}"

        threads = [
            threading.Thread(target=attempt, args=("switch off", switch_off)),
            threading.Thread(target=attempt, args=("add", add)),
        ]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=20)
        assert sorted(outcomes.values()).count("saved") == 1, outcomes
        assert not any(o.startswith("unexpected") for o in outcomes.values()), outcomes
