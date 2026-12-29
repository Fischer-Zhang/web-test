from __future__ import annotations

from sqlalchemy import text

from tests.param_console.grid_helpers import rows_of


def test_requires_login(client):
    resp = client.get("/api/param-console/anneal-report")
    assert resp.status_code == 401


def test_report_lists_standard_and_custom_side_by_side(viewer_client):
    resp = viewer_client.get("/api/param-console/anneal-report")
    assert resp.status_code == 200
    body = resp.json()

    standard_names = [r["grade_name"] for r in body["standard"]]
    assert "TEST-1008" in standard_names
    assert "TEST-1010" in standard_names
    # TEST-SCM415 is 停用 (inactive) and has no annealing row at all -- must
    # not appear in the report.
    assert "TEST-SCM415" not in standard_names

    row = next(r for r in body["standard"] if r["grade_name"] == "TEST-1008")
    # heat_hours/cool_hours/..._center are the database's own STORED
    # GENERATED columns -- this pins the same values already confirmed in
    # Phase 4's verification, not a value this report invented itself.
    assert row["heat_hours"] == 1.7
    assert row["cool_hours"] == 12.0
    assert row["heat_treat_hardness_center"] == 68.0
    assert row["heat_treat_hardness_unit"] == "HRB"
    hard = next(r for r in body["standard"] if r["grade_name"] == "TEST-1010")
    assert (hard["heat_treat_hardness_min"], hard["heat_treat_hardness_unit"]) == (20.0, "HRC")

    def forming(of: dict) -> tuple:
        return tuple(of[f"forming_hardness_{part}"] for part in ("min", "max", "unit"))

    assert forming(row) == (80.0, 90.0, "HRB")
    assert forming(hard) == (28.0, 35.0, "HRC")
    assert row["carbon"] == "0.06-0.08"
    # Not every grade has its carbon content filled in.
    assert next(r for r in body["standard"] if r["grade_name"] == "TEST-1010")["carbon"] is None

    custom = body["custom"]
    assert any(r["customer_product"] == "測試客戶-測試產品" for r in custom)


def test_rows_know_the_record_they_come_from(viewer_client):
    body = viewer_client.get("/api/param-console/anneal-report").json()

    grade = next(r for r in body["standard"] if r["grade_name"] == "TEST-1008")
    page = viewer_client.get(f"/api/param-console/steel-grades/{grade['grade_id']}")
    assert page.json()["name"] == "TEST-1008"

    on_page = {r["_record_key"]: r for r in rows_of(viewer_client, "anneal_cus")}
    assert body["custom"]
    for row in body["custom"]:
        there = on_page[row["record_key"]]
        for column in ("customer_product", "size_max_mm", "anneal_pass_no", "soak_temp"):
            assert there[column] == row[column]


def test_no_record_to_open_when_the_custom_page_is_switched_off(viewer_client, legacy_db):
    db, cleanup = legacy_db
    switch = "UPDATE console_grids SET is_active = :on WHERE grid_code = 'anneal_cus'"
    cleanup.append((switch, {"on": 1}))
    db.execute(text(switch), {"on": 0})
    db.commit()

    custom = viewer_client.get("/api/param-console/anneal-report").json()["custom"]
    assert [r["record_key"] for r in custom] == [None] * len(custom)
    assert custom
