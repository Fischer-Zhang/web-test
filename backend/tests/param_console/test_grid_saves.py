"""Saving through /api/param-console/grids for every one of the 7 tables, in
the shape the real page sends (see grid_helpers.py), and what happens with
input the database would refuse."""

from __future__ import annotations

import threading
from uuid import uuid4

import pytest
from sqlalchemy import text

from app.db.session import SessionLocal
from app.features.param_console.schemas.grid import GridSaveRow
from app.features.param_console.services.grid_engine.service import save_rows
from app.services.save_errors import SaveConflictError, SaveValidationError
from tests.param_console.grid_helpers import edit_of, fields_of, new_row, rows_of, save


def _uid() -> str:
    return uuid4().hex[:6]


@pytest.fixture
def track(legacy_db):
    """track("table", "WHERE ...", **params): delete those rows, and the
    change-log rows of that table, once the test is over."""
    db, cleanup = legacy_db
    last_log_id = db.execute(text("SELECT COALESCE(MAX(id), 0) FROM change_log")).scalar_one()
    db.commit()

    def _track(table: str, where: str, **params) -> None:
        cleanup.append((f"DELETE FROM {table} WHERE {where}", params))
        cleanup.append(
            (
                "DELETE FROM change_log WHERE id > :last AND table_name = :t",
                {"last": last_log_id, "t": table},
            )
        )

    return _track


def _log_of(client, table: str, record_key: str) -> list[dict]:
    items = client.get(
        "/api/param-console/change-log", params={"table_name": table, "page_size": 200}
    ).json()["items"]
    return [i for i in items if i["record_key"] == record_key]


def _cases() -> dict[str, dict]:
    """One made-up row per grid, one cell to edit, and how that edit must
    read in the change log."""
    u = _uid()
    return {
        "anneal_cus": {
            "table": "anneal_preset_custom",
            "where": ("customer_product = :c", {"c": f"虛構客戶-{u}"}),
            "new": {
                "customer_product": f"虛構客戶-{u}",
                "model_category": "Z9",
                "steel_grade": "ZZ45",
                "size_min_mm": "8",
                "size_max_mm": "16.50",
                "anneal_pass_no": "1",
                "soak_temp": "700",
                "soak_hours": "8",
                "hardness_min": "78",
                "hardness_max": "90",
                "hardness_target": "84",
            },
            "key": f"虛構客戶-{u}|Z9|ZZ45|8~16.5|1",
            "edit": {"soak_temp": "720"},
            "note": "保溫溫度 ℃ 原值 700->720",
        },
        "bar_form": {
            "table": "preset_bar_form",
            "where": ("dia_min_mm = 901", {}),
            "new": {"dia_min_mm": "901", "dia_max_mm": "905", "length_min_mm": "1000"},
            "key": "901|905",
            "edit": {"length_max_mm": "3000.5"},
            "note": "長度 上限 (mm) 原值 (空)->3000.5",
        },
        "coil_form": {
            "table": "preset_coil_form",
            "where": ("dia_min_mm = 901", {}),
            "new": {"dia_min_mm": "901", "dia_max_mm": "905", "coil_direction": "順時針"},
            "key": "901|905",
            "edit": {"coil_direction": ""},
            "note": "盤線方向 原值 順時針->(空)",
        },
        "corner_radius": {
            "table": "corner_radius",
            "where": ("code = :c", {"c": f"ZR-{u}"}),
            "new": {
                "code": f"ZR-{u}",
                "shape": "異形類",
                "size_gt": "901",
                "size_le": "905",
                "radius_mm": "0.250",
            },
            "key": f"ZR-{u}",
            "edit": {"radius_mm": "0.3"},
            "note": "R角 (mm) 原值 0.25->0.3",
        },
        "mls_defaults": {
            "table": "preset_basic_values",
            "where": ("param_name = :n", {"n": f"虛構參數-{u}"}),
            "new": {"category": "表面", "param_name": f"虛構參數-{u}", "default_value": "1 級"},
            "key": f"虛構參數-{u}",
            "edit": {"default_value": "2 級"},
            "note": "標準預設值 原值 1 級->2 級",
        },
        "packing": {
            "table": "preset_packing_methods",
            "where": ("code = :c", {"c": f"ZP-{u}"}),
            "new": {"code": f"ZP-{u}", "method_name": f"虛構包裝-{u}"},
            "key": f"ZP-{u}",
            "edit": {"note": "加防潮紙"},
            "note": "備註 原值 (空)->加防潮紙",
        },
        "prop_items": {
            "table": "prop_items",
            "where": ("item_code = :c", {"c": f"Z-{u}"}),
            "new": {
                "item_code": f"Z-{u}",
                "attr_name": "管理",
                "type_name": "管理作業",
                "level_no": "1",
                "item_name": "虛構項目",
                "manage_quality": "否",
                "manage_default": "否",
                "sort_order": "900",
            },
            "key": f"Z-{u}",
            "edit": {"item_name": "虛構項目（改名）"},
            "note": "項目 原值 虛構項目->虛構項目（改名）",
        },
    }


@pytest.mark.parametrize("grid_code", sorted(_cases()))
def test_every_grid_can_insert_load_edit_and_save(grid_code, editor_client, track):
    case = _cases()[grid_code]
    where, params = case["where"]
    track(case["table"], where, **params)

    resp = save(editor_client, grid_code, new_row(editor_client, grid_code, **case["new"]))
    assert resp.status_code == 200, resp.text
    assert resp.json()["inserted"] == 1

    loaded = next(r for r in rows_of(editor_client, grid_code) if r["_record_key"] == case["key"])
    edit = edit_of(editor_client, grid_code, loaded, **case["edit"])
    resp = save(editor_client, grid_code, edit)
    assert resp.status_code == 200, resp.text
    assert (resp.json()["inserted"], resp.json()["updated"]) == (0, 1)

    after = next(r for r in rows_of(editor_client, grid_code) if r["_record_key"] == case["key"])
    column, value = next(iter(case["edit"].items()))
    shown = "" if after[column] is None else str(after[column])
    assert shown == value or float(shown) == float(value)

    log = _log_of(editor_client, case["table"], case["key"])
    assert [i["action_type"] for i in log] == ["修改", "新增"]
    assert log[0]["change_note"] == case["note"]

    # The same edit again is stale now: refused, and it says which row and cell.
    resp = save(editor_client, grid_code, edit)
    assert resp.status_code == 409
    detail = resp.json()["detail"]
    assert detail["reason"] == "stale"
    assert detail["conflicts"] == [case["key"]]
    assert detail["issues"][0]["row"] == 0
    assert detail["issues"][0]["columns"] == [column]


# ---------------------------------------------------------------------------
# Input the database would refuse: always a 422/409 that names the cell
# ---------------------------------------------------------------------------


def _packing(client, **values):
    return new_row(client, "packing", **{"code": f"ZP-{_uid()}", "method_name": f"虛構-{_uid()}", **values})


def test_text_longer_than_its_column_is_a_clear_error(editor_client):
    # preset_packing_methods.code is VARCHAR(16); used to be a 500.
    resp = save(editor_client, "packing", _packing(editor_client, code="Z" * 17))
    assert resp.status_code == 422
    detail = resp.json()["detail"]
    assert detail["errors"] == ["‧新增的第 1 筆：代碼 不可超過 16 個字（目前 17 個）"]
    assert detail["issues"] == [
        {"row": 0, "columns": ["code"], "message": "代碼 不可超過 16 個字（目前 17 個）"}
    ]


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("0.1234", "最多只能有 3 位小數"),  # DECIMAL(6,3): MySQL would round it silently
        ("abc", "必須是數字"),
        ("NaN", "必須是數字"),
        ("Infinity", "必須是數字"),
        ("", "不可空白"),
        ("11", "必須介於 0–10"),
    ],
)
def test_bad_numbers_are_named(editor_client, value, expected):
    row = new_row(
        editor_client,
        "corner_radius",
        code=f"ZR-{_uid()}",
        shape="異形類",
        size_gt="901",
        size_le="905",
        radius_mm=value,
    )
    resp = save(editor_client, "corner_radius", row)
    assert resp.status_code == 422, resp.text
    (error,) = resp.json()["detail"]["errors"]
    assert "R角 (mm)" in error and expected in error
    assert resp.json()["detail"]["issues"][0]["columns"] == ["radius_mm"]


def test_text_typed_into_an_empty_number_cell_is_not_silently_dropped(editor_client, track):
    """"abc" used to be converted to None first, which equals the blank that
    was already there: "nothing changed", answered with a cheerful success."""
    track("preset_bar_form", "dia_min_mm = 911")
    row = new_row(editor_client, "bar_form", dia_min_mm="911", dia_max_mm="912")
    assert save(editor_client, "bar_form", row).status_code == 200
    loaded = next(r for r in rows_of(editor_client, "bar_form") if r["dia_min_mm"] == 911)

    resp = save(editor_client, "bar_form", edit_of(editor_client, "bar_form", loaded, twist_max="abc"))
    assert resp.status_code == 422
    assert resp.json()["detail"]["errors"] == ["‧911|912：扭轉度 < (mm/M) 必須是數字"]


def _anneal(client, customer: str, **values):
    base = {
        "customer_product": customer,
        "model_category": "Z1",
        "steel_grade": "ZZ45",
        "size_max_mm": "16",
        "anneal_pass_no": "1",
        "soak_temp": "700",
        "soak_hours": "8",
        "hardness_min": "78",
        "hardness_max": "90",
    }
    return new_row(client, "anneal_cus", **{**base, **values})


def test_blank_in_a_not_null_number_column_is_named_not_called_a_duplicate(editor_client):
    """console_fields calls HRB 下限/上限 optional, the table doesn't. This
    used to come back as 資料庫中已有相同資料."""
    resp = save(editor_client, "anneal_cus", _anneal(editor_client, f"虛構-{_uid()}", hardness_min=""))
    assert resp.status_code == 422
    assert resp.json()["detail"]["errors"] == ["‧新增的第 1 筆：HRB 下限 不可空白"]
    # ...and the page can tell beforehand.
    required = {f["column_name"] for f in fields_of(editor_client, "anneal_cus") if f["is_required"]}
    assert {"hardness_min", "hardness_max", "size_max_mm"} <= required
    assert "hardness_target" not in required and "model_category" not in required


def test_optional_text_in_a_not_null_column_may_stay_blank_and_be_edited(editor_client, track):
    customer = f"虛構-{_uid()}"
    track("anneal_preset_custom", "customer_product = :c", c=customer)
    resp = save(editor_client, "anneal_cus", _anneal(editor_client, customer, model_category=""))
    assert resp.status_code == 200, resp.text

    loaded = next(r for r in rows_of(editor_client, "anneal_cus") if r["customer_product"] == customer)
    assert loaded["model_category"] == ""
    resp = save(editor_client, "anneal_cus", edit_of(editor_client, "anneal_cus", loaded, soak_hours="9"))
    assert resp.status_code == 200, resp.text


def test_editing_one_group_is_not_blocked_by_a_problem_in_another(editor_client, legacy_db, track):
    """Excel writes to these tables too, so a row can already break a rule.
    Fixing something else in it must stay possible."""
    db, _ = legacy_db
    track("preset_bar_form", "dia_min_mm = 921")
    db.execute(
        text(
            "INSERT INTO preset_bar_form (dia_min_mm, dia_max_mm, length_min_mm, length_max_mm, is_active)"
            " VALUES (921, 922, 5000, 1000, 1)"
        )
    )
    db.commit()
    loaded = next(r for r in rows_of(editor_client, "bar_form") if r["dia_min_mm"] == 921)
    edit = edit_of(editor_client, "bar_form", loaded, twist_max="0.5")
    assert save(editor_client, "bar_form", edit).status_code == 200

    loaded = next(r for r in rows_of(editor_client, "bar_form") if r["dia_min_mm"] == 921)
    edit = edit_of(editor_client, "bar_form", loaded, length_min_mm="4000")
    resp = save(editor_client, "bar_form", edit)
    assert resp.status_code == 422
    assert "不可大於" in resp.json()["detail"]["errors"][0]


def test_value_stored_with_a_stray_space_can_still_be_edited(editor_client, legacy_db, track):
    db, _ = legacy_db
    code = f"ZP-{_uid()}"
    track("preset_packing_methods", "code = :c", c=code)
    db.execute(
        text("INSERT INTO preset_packing_methods (code, method_name, note) VALUES (:c, :m, '')"),
        {"c": code, "m": f"虛構 {code} "},
    )
    db.commit()
    loaded = next(r for r in rows_of(editor_client, "packing") if r["code"] == code)
    edit = edit_of(editor_client, "packing", loaded, method_name=f"改名 {code}", note="有備註")
    resp = save(editor_client, "packing", edit)
    assert resp.status_code == 200, resp.text


def test_duplicate_names_the_column_and_the_other_row(editor_client, track):
    a, b, name = f"ZP-{_uid()}", f"ZP-{_uid()}", f"虛構-{_uid()}"
    track("preset_packing_methods", "code IN (:a, :b)", a=a, b=b)
    resp = save(editor_client, "packing", _packing(editor_client, code=a, method_name=name))
    assert resp.status_code == 200

    # A different code, but the name is unique as well.
    resp = save(editor_client, "packing", _packing(editor_client, code=b, method_name=name))
    assert resp.status_code == 409
    detail = resp.json()["detail"]
    assert detail["reason"] == "duplicate"
    assert detail["duplicates"] == [f"新增的第 1 筆：「包裝方式」 和現有的「{a}」相同"]
    assert detail["issues"][0]["columns"] == ["method_name"]

    # Renaming an existing row onto a taken name used to be a 500.
    assert save(editor_client, "packing", _packing(editor_client, code=b)).status_code == 200
    loaded = next(r for r in rows_of(editor_client, "packing") if r["code"] == b)
    resp = save(editor_client, "packing", edit_of(editor_client, "packing", loaded, method_name=name))
    assert resp.status_code == 409
    assert f"「{a}」" in resp.json()["detail"]["duplicates"][0]


def test_duplicate_of_an_inactive_row_says_so(editor_client, track):
    code = f"ZP-{_uid()}"
    track("preset_packing_methods", "code = :c", c=code)
    row = _packing(editor_client, code=code, is_active="停用")
    assert save(editor_client, "packing", row).status_code == 200
    resp = save(editor_client, "packing", _packing(editor_client, code=code))
    assert resp.status_code == 409
    assert "停用" in resp.json()["detail"]["duplicates"][0]


def test_two_new_rows_with_the_same_key_are_named(editor_client):
    code = f"ZP-{_uid()}"
    first, second = _packing(editor_client, code=code), _packing(editor_client, code=code)
    resp = save(editor_client, "packing", first, second)
    assert resp.status_code == 422
    assert resp.json()["detail"]["errors"] == [f"‧新增的第 2 筆：和新增的第 1 筆重複（{code}）"]
    assert resp.json()["detail"]["issues"][0]["row"] == 1


def test_a_long_display_name_can_save(client, db_session, track):
    """updated_by is VARCHAR(32) on this table, display_name VARCHAR(50)."""
    from app.models.app_user import UserRole
    from tests.conftest import _login_as

    customer, long_name = f"虛構-{_uid()}", "長" * 40
    track("anneal_preset_custom", "customer_product = :c", c=customer)
    editor = _login_as(client, db_session, UserRole.editor, long_name)
    resp = save(editor, "anneal_cus", _anneal(editor, customer))
    assert resp.status_code == 200, resp.text
    row = next(r for r in rows_of(editor, "anneal_cus") if r["customer_product"] == customer)
    assert row["updated_by"] == "長" * 32
    log = _log_of(editor, "anneal_preset_custom", f"{customer}|Z1|ZZ45|16|1")
    assert log[0]["changed_by"] == long_name


# ---------------------------------------------------------------------------
# Overlapping size ranges
# ---------------------------------------------------------------------------


def _corner(client, code: str, gt: str, le: str, shape: str = "異形類", **values):
    return new_row(
        client, "corner_radius", code=code, shape=shape, size_gt=gt, size_le=le, radius_mm="0.2", **values
    )


def test_overlapping_range_is_refused_and_nothing_is_stored(editor_client, track):
    a, b, c = (f"ZR-{_uid()}" for _ in range(3))
    track("corner_radius", "code IN (:a, :b, :c)", a=a, b=b, c=c)
    assert save(editor_client, "corner_radius", _corner(editor_client, a, "951", "954")).status_code == 200

    # (953, 956] shares (953, 954]; the table's unique key would let it in.
    resp = save(
        editor_client,
        "corner_radius",
        _corner(editor_client, b, "954", "955"),  # only touches a: fine by itself
        _corner(editor_client, c, "953", "956"),
    )
    assert resp.status_code == 422
    detail = resp.json()["detail"]
    # c overlaps both a and b, and the b/c pair is reported once.
    assert len(detail["errors"]) == 2
    assert all("重疊" in e for e in detail["errors"])
    assert {i["columns"][0] for i in detail["issues"]} == {"size_gt"}
    codes = {r["code"] for r in rows_of(editor_client, "corner_radius")}
    assert a in codes and b not in codes and c not in codes


def test_inactive_and_other_shape_do_not_count_until_reactivated(editor_client, track):
    a, b, c = (f"ZR-{_uid()}" for _ in range(3))
    track("corner_radius", "code IN (:a, :b, :c)", a=a, b=b, c=c)
    resp = save(
        editor_client,
        "corner_radius",
        _corner(editor_client, a, "961", "964"),
        _corner(editor_client, b, "962", "965", is_active="停用"),
        _corner(editor_client, c, "962", "965", shape="長方形類"),
    )
    assert resp.status_code == 200, resp.text

    loaded = next(r for r in rows_of(editor_client, "corner_radius") if r["code"] == b)
    edit = edit_of(editor_client, "corner_radius", loaded, is_active="啟用")
    resp = save(editor_client, "corner_radius", edit)
    assert resp.status_code == 422
    assert f"「{a}」" in resp.json()["detail"]["errors"][0]


def test_an_overlap_already_in_the_data_does_not_block_other_edits(editor_client, legacy_db, track):
    db, _ = legacy_db
    a, b = f"ZR-{_uid()}", f"ZR-{_uid()}"
    track("corner_radius", "code IN (:a, :b)", a=a, b=b)
    for code, gt, le in ((a, 971, 974), (b, 972, 975)):
        db.execute(
            text(
                "INSERT INTO corner_radius (code, shape, size_gt, size_le, radius_mm)"
                " VALUES (:c, '異形類', :gt, :le, 0.2)"
            ),
            {"c": code, "gt": gt, "le": le},
        )
    db.commit()
    loaded = next(r for r in rows_of(editor_client, "corner_radius") if r["code"] == a)
    edit = edit_of(editor_client, "corner_radius", loaded, radius_mm="0.4")
    assert save(editor_client, "corner_radius", edit).status_code == 200


def test_empty_range_is_refused(editor_client):
    resp = save(editor_client, "bar_form", new_row(editor_client, "bar_form", dia_min_mm="5", dia_max_mm="5"))
    assert resp.status_code == 422
    assert "必須小於" in resp.json()["detail"]["errors"][0]


def test_gap_between_ranges_is_only_a_hint(editor_client, track):
    a, b = f"ZR-{_uid()}", f"ZR-{_uid()}"
    track("corner_radius", "code IN (:a, :b)", a=a, b=b)
    resp = save(
        editor_client,
        "corner_radius",
        _corner(editor_client, a, "981", "982"),
        _corner(editor_client, b, "983.5", "984"),
    )
    assert resp.status_code == 200
    assert "異形類：尺寸 982–983.5 沒有啟用中的設定" in resp.json()["warnings"]


@pytest.mark.parametrize(
    ("first", "second", "clash"),
    [
        (("", "16"), ("", "16"), None),  # same primary key: a duplicate, not an overlap
        (("", "16"), ("", "17"), False),  # two single sizes
        (("8", "20"), ("", "16"), True),  # a single size inside a range
        (("8", "20"), ("", "8"), False),  # the lower bound itself is not part of the range
        (("8", "20"), ("", "20"), None),  # the upper bound is, but is the same key again
        (("8", "20"), ("20", "25"), False),  # adjacent
        (("8", "20"), ("19", "25"), True),
        (("", "16"), ("16", "20"), False),
        (("16", "16"), ("10", "20"), True),  # "16 to 16" is the single size 16
    ],
)
def test_custom_annealing_single_sizes_and_ranges(editor_client, track, first, second, clash):
    customer = f"虛構-{_uid()}"
    track("anneal_preset_custom", "customer_product = :c", c=customer)

    def add(bounds):
        return save(
            editor_client,
            "anneal_cus",
            _anneal(editor_client, customer, size_min_mm=bounds[0], size_max_mm=bounds[1]),
        )

    assert add(first).status_code == 200
    resp = add(second)
    expected = {None: 409, False: 200, True: 422}[clash]
    assert resp.status_code == expected, resp.text


def test_two_people_adding_overlapping_ranges_at_once_cannot_both_win(legacy_db, track):
    for _ in range(4):
        codes = (f"ZR-{_uid()}", f"ZR-{_uid()}")
        track("corner_radius", "code IN (:a, :b)", a=codes[0], b=codes[1])
        barrier = threading.Barrier(2)
        outcomes: dict[str, str] = {}

        def attempt(code: str, gt: str, le: str, barrier=barrier, outcomes=outcomes) -> None:
            row = GridSaveRow(
                is_new=True,
                values={
                    "code": code,
                    "shape": "奇正形類",
                    "size_gt": gt,
                    "size_le": le,
                    "radius_mm": "0.2",
                    "is_active": "啟用",
                },
            )
            with SessionLocal() as db:
                barrier.wait(timeout=5)
                try:
                    save_rows(db, "corner_radius", [row], acting_user=code)
                    outcomes[code] = "saved"
                except (SaveValidationError, SaveConflictError) as exc:
                    outcomes[code] = type(exc).__name__
                except Exception as exc:  # surfaced by the assertion below
                    outcomes[code] = f"unexpected {exc!r}"

        threads = [
            threading.Thread(target=attempt, args=(codes[0], "991", "994")),
            threading.Thread(target=attempt, args=(codes[1], "993", "996")),
        ]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=20)
        assert sorted(outcomes.values()).count("saved") == 1, outcomes
        assert not any(o.startswith("unexpected") for o in outcomes.values()), outcomes
        db, _ = legacy_db
        db.execute(text("DELETE FROM corner_radius WHERE code IN (:a, :b)"), {"a": codes[0], "b": codes[1]})
        db.commit()
