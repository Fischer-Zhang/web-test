"""預設值查詢 (services/resolve.py). Every test works on a shape, a grade
and a customer of its own, so that other rows in the tables don't matter."""

from __future__ import annotations

from uuid import uuid4

import pytest
from sqlalchemy import text

from tests.param_console.grid_helpers import edit_of, new_row, rows_of, save

STATES = ("冷抽中間品", "冷抽最終品")


@pytest.fixture
def mark() -> str:
    return uuid4().hex[:6]


def _ask(client, **params):
    resp = client.get("/api/param-console/resolve", params=params)
    assert resp.status_code == 200, resp.text
    return resp.json()


def _table(answer, grid_code: str):
    return next((t for t in answer["tables"] if t["grid_code"] == grid_code), None)


def _segments(legacy_db, shape: str, *ranges: tuple[str, str, float, float]) -> None:
    db, cleanup = legacy_db
    mine = "FROM tolerance_segments WHERE shape = :s"
    cleanup.append((f"DELETE {mine}", {"s": shape}))
    cleanup.append((f"DELETE FROM tolerance_values WHERE segment_id IN (SELECT id {mine})", {"s": shape}))
    for code, param, low, high in ranges:
        db.execute(
            text(
                "INSERT INTO tolerance_segments"
                " (code, shape, shape_param, size_gt, size_le, created_by, updated_by)"
                " VALUES (:code, :shape, :param, :low, :high, 'pytest', 'pytest')"
            ),
            {"code": code, "shape": shape, "param": param, "low": low, "high": high},
        )
        for state in STATES:
            db.execute(
                text(
                    "INSERT INTO tolerance_values (segment_id, process_state, tol_minus, tol_plus)"
                    " SELECT id, :state, 0.05, 0 FROM tolerance_segments WHERE code = :code"
                ),
                {"state": state, "code": code},
            )
    db.commit()


def test_requires_login(client):
    assert client.get("/api/param-console/resolve", params={"size": 5}).status_code == 401
    assert client.get("/api/param-console/resolve/dimensions").status_code == 401


def test_the_tolerance_whose_range_covers_the_size(viewer_client, legacy_db, mark):
    shape = f"形{mark}"
    _segments(
        legacy_db,
        shape,
        (f"A{mark}", "對邊", 0, 6),
        (f"B{mark}", "對邊", 6, 10),
        (f"C{mark}", "對邊", 12, 20),
        (f"D{mark}", "厚度", 0, 30),
    )

    def codes(size) -> dict[str, str | None]:
        answer = _ask(viewer_client, shape=shape, size=size)["tolerances"]
        return {t["shape_param"]: t["segment"] and t["segment"]["code"] for t in answer}

    # low < size <= high: 6 still belongs to the first one.
    assert codes(6) == {"對邊": f"A{mark}", "厚度": f"D{mark}"}
    assert codes("6.01") == {"對邊": f"B{mark}", "厚度": f"D{mark}"}
    # In the gap, and past the end.
    assert codes(11) == {"對邊": None, "厚度": f"D{mark}"}
    assert codes(99) == {"對邊": None, "厚度": None}

    in_the_gap = _ask(viewer_client, shape=shape, size=11)["tolerances"]
    assert [t["covers"] for t in in_the_gap if t["shape_param"] == "對邊"] == [["0–10", "12–20"]]
    whole = _ask(viewer_client, shape=shape, size=5)["tolerances"][-1]["segment"]
    assert {v["process_state"] for v in whole["values"]} == set(STATES)


def test_each_dimension_goes_by_its_own_size(viewer_client, legacy_db, mark):
    shape = f"形{mark}"
    params = {"寬": "W", "高": "H", "對角": "D"}
    _segments(
        legacy_db,
        shape,
        *(
            (f"{c}{n}{mark}", p, low, low + 10)
            for p, c in params.items()
            for n, low in enumerate((0, 10, 20, 30))
        ),
    )

    def codes(**asked) -> dict[str, tuple[float, str | None]]:
        answer = _ask(viewer_client, **asked)["tolerances"]
        return {
            t["shape_param"]: (t["size"], t["segment"] and t["segment"]["code"][:2])
            for t in answer
            if t["shape"] == shape
        }

    assert codes(shape=shape, width=30, height=10, diagonal="31.6") == {
        "寬": (30, "W2"),
        "高": (10, "H0"),
        "對角": (31.6, "D3"),
    }
    # What wasn't measured isn't answered with another dimension's size.
    assert codes(shape=shape, height=10) == {"高": (10, "H0")}
    assert codes(shape=shape, size=10) == {}
    # Without a shape there is just the one size, for whatever it may be.
    assert codes(size=15) == {"寬": (15, "W1"), "高": (15, "H1"), "對角": (15, "D1")}

    found = viewer_client.get("/api/param-console/resolve/dimensions").json()
    assert set(found[shape]) == set(params)
    assert found["圓形類"] == ["直徑"]


def test_the_radius_goes_by_the_height(viewer_client):
    # db/dev_seed.sql: 長方形類 0–15.
    def radius(**asked):
        return _table(_ask(viewer_client, shape="長方形類", **asked), "corner_radius")

    assert [r["code"] for r in radius(width=30, height=10)["rows"]] == ["TEST-RCR-01"]
    assert radius(width=10, height=30)["rows"] == []
    assert radius(width=10) is None
    # No 線徑 to look these up by.
    assert _table(_ask(viewer_client, shape="長方形類", width=5, height=5), "bar_form") is None
    even = _table(_ask(viewer_client, shape="偶正形類", size=12, diagonal=5), "corner_radius")
    assert [r["code"] for r in even["rows"]] == ["TEST-EPR-02"]


@pytest.mark.parametrize("name", ["width", "height", "diagonal"])
def test_a_dimension_that_is_none(viewer_client, name):
    assert viewer_client.get("/api/param-console/resolve", params={name: "0"}).status_code == 422


def test_every_shape_unless_one_is_asked_for(viewer_client, legacy_db, mark):
    _segments(legacy_db, f"形{mark}", (f"A{mark}", "對邊", 0, 6))
    shapes = {t["shape"] for t in _ask(viewer_client, size=5)["tolerances"]}
    assert {f"形{mark}", "圓形類"} <= shapes
    assert _ask(viewer_client, size=5, shape="沒有這種形狀")["tolerances"] == []


def test_grid_rows_that_apply_and_those_switched_off(editor_client, legacy_db, mark):
    _, cleanup = legacy_db
    cleanup.append(("DELETE FROM corner_radius WHERE code LIKE :c", {"c": f"{mark}%"}))
    cleanup.append(("DELETE FROM change_log WHERE record_key LIKE :c", {"c": f"{mark}%"}))
    rows = [
        new_row(editor_client, "corner_radius", shape="異形類", **values)
        for values in (
            {"code": f"{mark}-0", "size_gt": 700, "size_le": 710, "radius_mm": 0.2},
            {"code": f"{mark}-1", "size_gt": 710, "size_le": 720, "radius_mm": 0.4},
        )
    ]
    assert save(editor_client, "corner_radius", *rows).status_code == 200

    found = _table(_ask(editor_client, size=715, shape="異形類"), "corner_radius")
    assert [r["code"] for r in found["rows"]] == [f"{mark}-1"]
    assert found["rows"][0]["radius_mm"] == 0.4
    assert found["rows"][0]["_record_key"] == f"{mark}-1"
    assert found["gaps"] == []
    labels = [f["label"] for f in found["fields"]]
    assert "R角 (mm)" in labels and not {"狀態", "最後修改者"} & set(labels)
    assert _table(_ask(editor_client, size=715, shape="長方形類"), "corner_radius")["rows"] == []

    loaded = next(r for r in rows_of(editor_client, "corner_radius") if r["code"] == f"{mark}-1")
    off = edit_of(editor_client, "corner_radius", loaded, is_active="停用")
    assert save(editor_client, "corner_radius", off).status_code == 200
    found = _table(_ask(editor_client, size=715, shape="異形類"), "corner_radius")
    assert found["rows"] == []
    [gap] = found["gaps"]
    assert (gap["group"], gap["inactive"]) == ("異形類", 1)
    assert "700–710" in gap["covers"]


def test_a_shape_without_a_radius_is_named(editor_client, legacy_db, mark):
    """One shape has the size and the other doesn't: showing only the first
    would look as if that were all there is to it."""
    _, cleanup = legacy_db
    cleanup.append(("DELETE FROM corner_radius WHERE code LIKE :c", {"c": f"{mark}%"}))
    cleanup.append(("DELETE FROM change_log WHERE record_key LIKE :c", {"c": f"{mark}%"}))
    rows = [
        new_row(editor_client, "corner_radius", code=f"{mark}-{shape}", shape=shape, radius_mm=0.2, **sizes)
        for shape, sizes in (
            ("異形類", {"size_gt": 800, "size_le": 820}),
            ("奇正形類", {"size_gt": 800, "size_le": 810}),
        )
    ]
    assert save(editor_client, "corner_radius", *rows).status_code == 200

    found = _table(_ask(editor_client, size=815), "corner_radius")
    assert [r["shape"] for r in found["rows"]] == ["異形類"]
    gaps = {g["group"]: g for g in found["gaps"]}
    assert "800–810" in gaps["奇正形類"]["covers"]
    assert "異形類" not in gaps


def test_bar_and_coil_go_by_size_alone(viewer_client):
    answer = _ask(viewer_client, size=5, shape="沒有這種形狀")
    assert len(_table(answer, "bar_form")["rows"]) == 1
    # The seed data leaves 6–8 out (db/dev_seed.sql).
    gap = _table(_ask(viewer_client, size=7), "coil_form")
    assert gap["rows"] == []
    assert gap["gaps"] == [{"group": "", "covers": ["3–6", "8–16"], "inactive": 0}]
    assert _table(_ask(viewer_client, steel_grade="S55C"), "bar_form") is None


def _custom(client, mark: str, **values):
    row = {
        "customer_product": f"客戶{mark}-產品",
        "model_category": "",
        "steel_grade": f"鋼{mark}",
        "anneal_pass_no": 1,
        "soak_temp": 700,
        "soak_hours": 8,
        "hardness_min": 70,
        "hardness_max": 80,
        **values,
    }
    return new_row(client, "anneal_cus", **row)


@pytest.fixture
def custom(editor_client, legacy_db, mark):
    """One range, one single size and a second pass, for one customer."""
    _, cleanup = legacy_db
    cleanup.append(("DELETE FROM anneal_preset_custom WHERE customer_product LIKE :c", {"c": f"客戶{mark}%"}))
    cleanup.append(("DELETE FROM change_log WHERE record_key LIKE :c", {"c": f"客戶{mark}%"}))
    resp = save(
        editor_client,
        "anneal_cus",
        _custom(editor_client, mark, size_min_mm=10, size_max_mm=16, soak_temp=701),
        _custom(editor_client, mark, size_min_mm="", size_max_mm=20, soak_temp=702),
        _custom(editor_client, mark, size_min_mm=10, size_max_mm=16, anneal_pass_no=2, soak_temp=703),
    )
    assert resp.status_code == 200, resp.text

    def temps(**asked) -> list[float]:
        return [r["soak_temp"] for r in _table(_ask(editor_client, **asked), "anneal_cus")["rows"]]

    return temps


def test_custom_annealing_by_grade_customer_size_and_pass(custom, editor_client, mark):
    assert custom(steel_grade=f"鋼{mark}") == [701, 703, 702]
    assert custom(customer=f"戶{mark}", size=16) == [701, 703]
    assert custom(customer=f"戶{mark}", size=16, pass_no=2) == [703]
    # A single size is just that size.
    assert custom(customer=f"戶{mark}", size=20) == [702]
    assert custom(customer=f"戶{mark}", size=19) == []
    assert custom(customer=f"戶{mark}", steel_grade="別的鋼種") == []
    # A size alone doesn't bring up what was agreed with every customer.
    assert _table(_ask(editor_client, size=16), "anneal_cus") is None


def test_a_row_may_be_about_several_grades(custom, editor_client, mark):
    """The table's own comment on that column: 「鋼種，可能含複值」."""
    both = {"size_min_mm": "", "size_max_mm": 30}
    resp = save(
        editor_client,
        "anneal_cus",
        _custom(editor_client, mark, steel_grade=f"鋼{mark}、甲{mark}", soak_temp=704, **both),
        _custom(editor_client, mark, steel_grade=f"乙{mark} / 甲{mark}-H", soak_temp=705, **both),
    )
    assert resp.status_code == 200, resp.text
    assert custom(steel_grade=f"甲{mark}") == [704]
    assert custom(steel_grade=f"乙{mark}") == [705]
    assert custom(steel_grade=f"甲{mark}-h") == [705]
    # What the suggestions under the box offer is the whole text.
    assert custom(steel_grade=f"鋼{mark}、甲{mark}") == [704]
    assert custom(steel_grade=f"鋼{mark}", size=30) == [704]


def test_a_grade_by_any_of_its_names(custom, editor_client, legacy_db, mark):
    db, cleanup = legacy_db
    name = f"PYTEST-{mark}"
    cleanup.append(("DELETE FROM steel_grades WHERE name = :n", {"n": name}))
    cleanup.append(
        (
            "DELETE FROM steel_annealing WHERE grade_id IN (SELECT id FROM steel_grades WHERE name = :n)",
            {"n": name},
        )
    )
    db.execute(
        text(
            "INSERT INTO steel_grades (standard, category, name, short_name, status, created_by, updated_by)"
            " VALUES ('測試', '測試', :n, :s, '停用', 'pytest', 'pytest')"
        ),
        {"n": name, "s": f"鋼{mark}"},
    )
    db.execute(
        text(
            "INSERT INTO steel_annealing (grade_id, hold_temp, heat_rate, cool_rate, cool_to_temp)"
            " SELECT id, 720, 100, 10, 600 FROM steel_grades WHERE name = :n"
        ),
        {"n": name},
    )
    db.commit()

    # Upper or lower case, and the short name that 退火客製 goes by.
    for typed in (name, name.lower(), f"鋼{mark}"):
        answer = _ask(editor_client, steel_grade=typed)
        [grade] = answer["grades"]
        assert (grade["name"], grade["status"]) == (name, "停用")
        assert grade["annealing"]["hold_temp"] == 720
        assert len(_table(answer, "anneal_cus")["rows"]) == 3
    assert _ask(editor_client, steel_grade="沒有這個鋼種")["grades"] == []


def test_nothing_asked_nothing_answered(viewer_client):
    assert _ask(viewer_client) == {"tolerances": [], "grades": [], "tables": []}


@pytest.mark.parametrize("size", ["0", "-1", "abc", "NaN", "1e9"])
def test_a_size_that_is_none(viewer_client, size):
    assert viewer_client.get("/api/param-console/resolve", params={"size": size}).status_code == 422


def test_what_can_be_asked_about(custom, viewer_client, mark):
    def values(name: str) -> list[str]:
        found = viewer_client.get(f"/api/param-console/lookups/{name}").json()
        assert len(found) == len(set(found))
        return found

    assert {"圓形類", "偶正形類", "長方形類"} <= set(values("shapes"))
    assert {"TEST-1008", f"鋼{mark}"} <= set(values("steel-names"))
    assert f"客戶{mark}-產品" in values("customers")
