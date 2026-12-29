from __future__ import annotations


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
