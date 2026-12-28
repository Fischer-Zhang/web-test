"""Changing the size range of rows that already exist (R角大小, 直棒型體,
盤線型體, 退火客製), in the shape the real page sends."""

from __future__ import annotations

from uuid import uuid4

import pytest
from sqlalchemy import text

from tests.param_console.grid_helpers import edit_of, fields_of, new_row, rows_of, save


@pytest.fixture
def clean(legacy_db):
    """clean("table", "WHERE ...", **params), as in test_grid_saves.track."""
    db, cleanup = legacy_db
    last = db.execute(text("SELECT COALESCE(MAX(id), 0) FROM change_log")).scalar_one()
    db.commit()

    def _clean(table: str, where: str, **params) -> None:
        cleanup.append((f"DELETE FROM {table} WHERE {where}", params))
        cleanup.append(("DELETE FROM change_log WHERE id > :l AND table_name = :t", {"l": last, "t": table}))

    return _clean


@pytest.fixture
def corners(editor_client, clean):
    """Three radii of one shape: 900–910, 910–920, 920–930."""
    mark = uuid4().hex[:6]
    codes = [f"ZR-{mark}{n}" for n in "abc"]
    clean("corner_radius", "code LIKE :c", c=f"ZR-{mark}%")
    new = [
        new_row(
            editor_client,
            "corner_radius",
            code=c,
            shape="異形類",
            size_gt=low,
            size_le=low + 10,
            radius_mm=0.2,
        )
        for c, low in zip(codes, (900, 910, 920), strict=True)
    ]
    assert save(editor_client, "corner_radius", *new).status_code == 200
    return codes


def _row(client, grid_code: str, **wanted) -> dict:
    return next(r for r in rows_of(client, grid_code) if all(r[k] == v for k, v in wanted.items()))


def _edit(client, code: str, **changes) -> dict:
    return edit_of(client, "corner_radius", _row(client, "corner_radius", code=code), **changes)


def _ranges(client, codes: list[str]) -> list[tuple[float, float]]:
    rows = {r["code"]: r for r in rows_of(client, "corner_radius")}
    return [(rows[c]["size_gt"], rows[c]["size_le"]) for c in codes]


def _log(client, table: str, key: str) -> list[tuple[str, str]]:
    items = client.get(
        "/api/param-console/change-log", params={"table_name": table, "page_size": 200}
    ).json()["items"]
    return [(i["action_type"], i["change_note"]) for i in items if i["record_key"] == key]


@pytest.mark.parametrize(
    ("grid_code", "low", "high"),
    [
        ("corner_radius", "size_gt", "size_le"),
        ("bar_form", "dia_min_mm", "dia_max_mm"),
        ("coil_form", "dia_min_mm", "dia_max_mm"),
        ("anneal_cus", "size_min_mm", "size_max_mm"),
    ],
)
def test_the_page_is_told_that_the_range_can_be_edited(editor_client, legacy_db, grid_code, low, high):
    schema = editor_client.get(f"/api/param-console/grids/{grid_code}/schema").json()
    assert schema["size_range"] == {"low": low, "high": high}
    modes = {f["column_name"]: f["edit_mode"] for f in schema["fields"]}
    assert (modes[low], modes[high]) == ("Y", "Y")
    # What else identifies a row still can't be changed, and neither did the
    # setting that Excel reads.
    others = {f["column_name"] for f in schema["fields"] if f["is_key"]} - {low, high}
    assert all(modes[c] == "NEW" for c in others)
    db, _ = legacy_db
    stored = db.scalars(
        text("SELECT edit_mode FROM console_fields WHERE grid_code = :g AND column_name IN (:a, :b)"),
        {"g": grid_code, "a": low, "b": high},
    )
    assert set(stored) == {"NEW"}


def test_other_tables_have_no_range(viewer_client):
    assert viewer_client.get("/api/param-console/grids/packing/schema").json()["size_range"] is None


def test_cutting_a_range_in_two(editor_client, corners):
    a, b, c = corners
    added = f"{a[:-1]}d"
    resp = save(
        editor_client,
        "corner_radius",
        _edit(editor_client, a, size_le="905"),
        new_row(
            editor_client,
            "corner_radius",
            code=added,
            shape="異形類",
            size_gt="905",
            size_le="910",
            radius_mm="0.3",
        ),
    )
    assert resp.status_code == 200, resp.text
    assert _ranges(editor_client, [a, added, b, c]) == [(900, 905), (905, 910), (910, 920), (920, 930)]
    assert _log(editor_client, "corner_radius", a)[0] == ("修改", "尺寸 ≤ (mm) 原值 910->905")


def test_a_range_moves_to_where_the_next_one_was(editor_client, corners):
    """The unique key would refuse the first of these if they were written
    one after the other."""
    moves = [("910", "920"), ("920", "930"), ("930", "940")]
    edits = [
        _edit(editor_client, code, size_gt=low, size_le=high)
        for code, (low, high) in zip(corners, moves, strict=True)
    ]
    resp = save(editor_client, "corner_radius", *edits)
    assert resp.status_code == 200, resp.text
    assert resp.json()["updated"] == 3
    assert _ranges(editor_client, corners) == [(910, 920), (920, 930), (930, 940)]


def test_overlap_empty_and_reversed_are_refused(editor_client, corners):
    a, *_ = corners
    for changes, message in (
        ({"size_le": "915"}, "重疊"),
        ({"size_le": "900"}, "必須小於"),
        ({"size_le": "899"}, "不可大於"),
        ({"size_le": ""}, "不可空白"),
        ({"size_le": "905.123"}, "小數"),
    ):
        resp = save(editor_client, "corner_radius", _edit(editor_client, a, **changes))
        assert resp.status_code == 422, (changes, resp.text)
        assert message in resp.json()["detail"]["errors"][0]
    assert _ranges(editor_client, corners)[0] == (900, 910)


def test_the_range_of_a_row_switched_off_is_taken(editor_client, corners):
    """The unique key counts those too. 形狀 is part of it but not of the request."""
    a, b, _ = corners
    assert save(editor_client, "corner_radius", _edit(editor_client, b, is_active="停用")).status_code == 200
    resp = save(editor_client, "corner_radius", _edit(editor_client, a, size_gt="910", size_le="920"))
    assert resp.status_code == 409
    [message] = resp.json()["detail"]["duplicates"]
    assert f"「{b}」" in message and "停用" in message
    assert _ranges(editor_client, corners)[0] == (900, 910)


def test_somebody_else_changed_the_range_first(editor_client, corners):
    mine = _edit(editor_client, corners[2], size_le="940")
    assert (
        save(editor_client, "corner_radius", _edit(editor_client, corners[2], size_le="935")).status_code
        == 200
    )
    resp = save(editor_client, "corner_radius", mine)
    assert resp.status_code == 409
    assert resp.json()["detail"]["reason"] == "stale"
    assert _ranges(editor_client, corners)[2] == (920, 935)


@pytest.mark.parametrize("grid_code", ["bar_form", "coil_form"])
def test_where_the_range_is_the_key(editor_client, clean, grid_code):
    table = f"preset_{grid_code}"
    clean(table, "dia_min_mm >= 900")
    new = [new_row(editor_client, grid_code, dia_min_mm=low, dia_max_mm=low + 10) for low in (900, 910)]
    assert save(editor_client, grid_code, *new).status_code == 200

    first, second = (_row(editor_client, grid_code, dia_min_mm=low) for low in (900, 910))
    other = next(
        f["column_name"]
        for f in fields_of(editor_client, grid_code)
        if f["edit_mode"] == "Y" and "_max" in f["column_name"] and "dia" not in f["column_name"]
    )
    resp = save(
        editor_client,
        grid_code,
        edit_of(editor_client, grid_code, first, dia_min_mm="910", dia_max_mm="920", **{other: "77"}),
        edit_of(editor_client, grid_code, second, dia_min_mm="920", dia_max_mm="930.5"),
    )
    assert resp.status_code == 200, resp.text
    # Each still is the row it was: the value went along with the first.
    assert _row(editor_client, grid_code, dia_min_mm=910)[other] == 77
    assert _row(editor_client, grid_code, dia_min_mm=920)[other] is None
    # The link on the row goes by the new key, and so does the log.
    key = _row(editor_client, grid_code, dia_min_mm=920)["_record_key"]
    assert key == "920|930.5"
    assert [note for action, note in _log(editor_client, table, key) if action == "修改"] == [
        "線径 ≤ (mm) 原值 920->930.5",
        "線径 > (mm) 原值 910->920",
    ]


def test_custom_annealing_from_a_range_to_a_single_size(editor_client, clean):
    customer = f"虛構-{uuid4().hex[:6]}"
    clean("anneal_preset_custom", "customer_product = :c", c=customer)
    row = new_row(
        editor_client,
        "anneal_cus",
        customer_product=customer,
        steel_grade="ZZ1",
        size_min_mm="10",
        size_max_mm="16",
        anneal_pass_no="1",
        soak_temp="700",
        soak_hours="8",
        hardness_min="70",
        hardness_max="80",
    )
    assert save(editor_client, "anneal_cus", row).status_code == 200

    def change(**changes):
        loaded = _row(editor_client, "anneal_cus", customer_product=customer)
        return save(editor_client, "anneal_cus", edit_of(editor_client, "anneal_cus", loaded, **changes))

    assert change(size_min_mm="").status_code == 200
    assert (
        _row(editor_client, "anneal_cus", customer_product=customer)["_record_key"] == f"{customer}||ZZ1|16|1"
    )
    assert change(size_min_mm="8", size_max_mm="20").status_code == 200
    assert _row(editor_client, "anneal_cus", customer_product=customer)["size_max_mm"] == 20
    assert change(size_max_mm="").status_code == 422


def test_a_viewer_cannot(viewer_client):
    row = rows_of(viewer_client, "corner_radius")[0]
    edit = edit_of(viewer_client, "corner_radius", row, size_le="999")
    assert save(viewer_client, "corner_radius", edit).status_code == 403
