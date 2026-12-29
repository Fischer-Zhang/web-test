from __future__ import annotations

from sqlalchemy import text


def test_overview_requires_login(client):
    resp = client.get("/api/param-console/overview")
    assert resp.status_code == 401


def test_overview_search_finds_inserted_tolerance_row(viewer_client, legacy_db):
    db, cleanup = legacy_db

    db.execute(
        text(
            "INSERT INTO tolerance_segments "
            "(code, shape, shape_param, size_gt, size_le, created_by, updated_by) "
            "VALUES ('PYTEST-OV-01', 'PYTEST形狀', 'PYTEST參數', 0, 1, 'pytest', 'pytest')"
        )
    )
    seg_id = db.execute(text("SELECT LAST_INSERT_ID()")).scalar_one()
    cleanup.append(("DELETE FROM tolerance_segments WHERE id = :sid", {"sid": seg_id}))

    db.execute(
        text(
            "INSERT INTO tolerance_values (segment_id, process_state, tol_minus, tol_plus) "
            "VALUES (:sid, '冷抽中間品', 0.05, 0.05)"
        ),
        {"sid": seg_id},
    )
    cleanup.append(("DELETE FROM tolerance_values WHERE segment_id = :sid", {"sid": seg_id}))
    db.commit()

    # A keyword nobody else's data should contain -> exactly our one row.
    resp = viewer_client.get("/api/param-console/overview", params={"keyword": "PYTEST形狀"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["total"] == 1
    assert body["items"][0]["target"] == "PYTEST形狀"
    assert body["items"][0]["source_table"] == "tolerance_values"
    assert body["items"][0]["category"] == "尺寸公差"


def test_overview_no_keyword_returns_everything_paginated(viewer_client):
    resp = viewer_client.get("/api/param-console/overview", params={"page": 1, "page_size": 2})
    assert resp.status_code == 200
    body = resp.json()
    assert body["page"] == 1
    assert body["page_size"] == 2
    assert len(body["items"]) <= 2
    assert body["total"] >= len(body["items"])


def test_overview_keyword_with_no_match_returns_empty(viewer_client):
    resp = viewer_client.get("/api/param-console/overview", params={"keyword": "找不到的關鍵字PYTEST999"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["total"] == 0
    assert body["items"] == []


def _tolerance(db, cleanup, code: str, shape: str) -> int:
    db.execute(
        text(
            "INSERT INTO tolerance_segments"
            " (code, shape, shape_param, size_gt, size_le, created_by, updated_by)"
            " VALUES (:c, :s, '直徑', 0, 1, 'pytest', 'pytest')"
        ),
        {"c": code, "s": shape},
    )
    seg_id = db.execute(text("SELECT LAST_INSERT_ID()")).scalar_one()
    cleanup.append(("DELETE FROM tolerance_segments WHERE id = :sid", {"sid": seg_id}))
    cleanup.append(("DELETE FROM tolerance_values WHERE segment_id = :sid", {"sid": seg_id}))
    db.execute(
        text("INSERT INTO tolerance_values VALUES (:sid, '冷抽中間品', 0.05, 0.05)"), {"sid": seg_id}
    )
    db.commit()
    return seg_id


def _found(client, **params) -> list[str]:
    resp = client.get("/api/param-console/overview", params=params)
    assert resp.status_code == 200, resp.text
    return [i["item_key"] for i in resp.json()["items"]]


def test_wildcards_are_ordinary_characters(viewer_client, legacy_db):
    db, cleanup = legacy_db
    _tolerance(db, cleanup, "PYTEST_1", "PYTEST甲")
    _tolerance(db, cleanup, "PYTESTX1", "PYTEST乙")
    assert _found(viewer_client, keyword="PYTEST_1") == ["PYTEST_1|冷抽中間品"]
    assert _found(viewer_client, keyword="PYTEST%") == []


def test_every_word_has_to_appear(viewer_client, legacy_db):
    db, cleanup = legacy_db
    _tolerance(db, cleanup, "PYTEST-W1", "PYTEST甲")
    assert _found(viewer_client, keyword="冷抽中間品 PYTEST甲") == ["PYTEST-W1|冷抽中間品"]
    assert _found(viewer_client, keyword="冷抽最終品 PYTEST甲") == []


def test_what_is_not_in_use_only_shows_when_asked_for(viewer_client, legacy_db):
    db, cleanup = legacy_db
    for name, status in (("PYTEST-OV-ON", "使用中"), ("PYTEST-OV-OFF", "停用")):
        db.execute(
            text(
                "INSERT INTO steel_grades (standard, category, name, status, created_by, updated_by)"
                " VALUES ('PYTEST', 'PYTEST', :n, :s, 'pytest', 'pytest')"
            ),
            {"n": name, "s": status},
        )
        grade_id = db.execute(text("SELECT LAST_INSERT_ID()")).scalar_one()
        cleanup.append(("DELETE FROM steel_grades WHERE id = :g", {"g": grade_id}))
        cleanup.append(("DELETE FROM steel_compositions WHERE grade_id = :g", {"g": grade_id}))
        db.execute(
            text("INSERT INTO steel_compositions (grade_id, element, raw_text) VALUES (:g, 'C', '0.1')"),
            {"g": grade_id},
        )
    db.commit()
    assert _found(viewer_client, keyword="PYTEST-OV") == ["PYTEST-OV-ON"]
    both = ["PYTEST-OV-ON", "PYTEST-OV-OFF"]
    assert _found(viewer_client, keyword="PYTEST-OV", include_inactive=True) == both
    assert _found(viewer_client, keyword="PYTEST-OV", category="材質") == ["PYTEST-OV-ON"]
    assert _found(viewer_client, keyword="PYTEST-OV", category="尺寸公差") == []


def test_every_grade_has_a_row_for_each_of_its_hardnesses(viewer_client, legacy_db):
    db, cleanup = legacy_db
    ids = {}
    for name, status, low, high, unit in (
        ("PYTEST-HRD-1", "使用中", 80, 90.5, "HRB"),
        ("PYTEST-HRD-2", "使用中", None, 22, "HRC"),
        ("PYTEST-HRD-3", "使用中", 100, None, "HRB"),
        ("PYTEST-HRD-4", "使用中", None, None, None),
        ("PYTEST-HRD-5", "停用", 28, 35, "HRC"),
    ):
        db.execute(
            text(
                "INSERT INTO steel_grades (standard, category, name, status, created_by, updated_by)"
                " VALUES ('PYTEST', 'PYTEST', :n, :s, 'pytest', 'pytest')"
            ),
            {"n": name, "s": status},
        )
        ids[name] = db.execute(text("SELECT LAST_INSERT_ID()")).scalar_one()
        cleanup.append(("DELETE FROM steel_grades WHERE id = :g", {"g": ids[name]}))
        cleanup.append(("DELETE FROM steel_annealing WHERE grade_id = :g", {"g": ids[name]}))
        db.execute(
            text(
                "INSERT INTO steel_annealing (grade_id, hold_temp, heat_rate, cool_rate, cool_to_temp,"
                " heat_treat_hardness_min, heat_treat_hardness_max, heat_treat_hardness_unit,"
                " forming_hardness_min, forming_hardness_max, forming_hardness_unit)"
                " VALUES (:g, 720, 100, 10, 600, 60, 75, 'HRB', :low, :high, :unit)"
            ),
            {"g": ids[name], "low": low, "high": high, "unit": unit},
        )
    db.commit()

    def rows(keyword: str, **params) -> list[dict]:
        resp = viewer_client.get("/api/param-console/overview", params={"keyword": keyword, **params})
        assert resp.status_code == 200, resp.text
        return resp.json()["items"]

    forming = rows("PYTEST-HRD 成型加工", include_inactive=True)
    assert [(r["target"], r["value_text"], r["unit"]) for r in forming] == [
        ("PYTEST-HRD-1", "80–90.5", "HRB"),
        ("PYTEST-HRD-2", "≤22", "HRC"),
        ("PYTEST-HRD-3", "≥100", "HRB"),  # not "≥1"
        ("PYTEST-HRD-5", "28–35", "HRC"),
    ]
    # Where a click on the row leads.
    assert (forming[0]["source_table"], forming[0]["source_id"]) == ("steel_annealing", ids["PYTEST-HRD-1"])
    in_use = [r["target"] for r in rows("PYTEST-HRD 成型加工")]
    assert in_use == ["PYTEST-HRD-1", "PYTEST-HRD-2", "PYTEST-HRD-3"]
    assert len(rows("PYTEST-HRD 熱處理", include_inactive=True)) == 5
    # One grade: the conditions first, then what they lead to.
    one = [r["subcategory"] for r in rows("PYTEST-HRD-1")]
    assert one == ["退火條件", "熱處理硬度", "成型加工硬度"]
