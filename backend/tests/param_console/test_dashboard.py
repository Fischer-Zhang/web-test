from __future__ import annotations

from sqlalchemy import text


def test_dashboard_requires_login(client):
    resp = client.get("/api/param-console/dashboard")
    assert resp.status_code == 401


def test_dashboard_counts_reflect_inserted_rows(viewer_client, legacy_db):
    db, cleanup = legacy_db

    before = viewer_client.get("/api/param-console/dashboard").json()

    db.execute(
        text(
            "INSERT INTO steel_grades (standard, category, name, status, created_by, updated_by) "
            "VALUES ('PYTEST', 'PYTEST', 'PYTEST-GRADE-1', '使用中', 'pytest', 'pytest')"
        )
    )
    grade_id = db.execute(text("SELECT LAST_INSERT_ID()")).scalar_one()
    cleanup.append(("DELETE FROM steel_grades WHERE id = :gid", {"gid": grade_id}))

    db.execute(
        text(
            "INSERT INTO steel_annealing (grade_id, hold_temp, heat_rate, cool_rate, cool_to_temp) "
            "VALUES (:gid, 700, 100, 10, 600)"
        ),
        {"gid": grade_id},
    )
    cleanup.append(("DELETE FROM steel_annealing WHERE grade_id = :gid", {"gid": grade_id}))

    db.execute(
        text(
            "INSERT INTO tolerance_segments "
            "(code, shape, shape_param, size_gt, size_le, created_by, updated_by) "
            "VALUES ('PYTEST-SEG-1', 'PYTEST', 'PYTEST', 0, 1, 'pytest', 'pytest')"
        )
    )
    cleanup.append(("DELETE FROM tolerance_segments WHERE code = 'PYTEST-SEG-1'", {}))

    db.execute(
        text(
            "INSERT INTO change_log (action_type, table_name, record_key, changed_by) "
            "VALUES ('新增', 'steel_grades', 'PYTEST-GRADE-1', 'pytest')"
        )
    )
    cleanup.append(("DELETE FROM change_log WHERE record_key = 'PYTEST-GRADE-1'", {}))

    db.commit()

    after = viewer_client.get("/api/param-console/dashboard").json()

    assert after["total_grades"] == before["total_grades"] + 1
    assert after["active_grades"] == before["active_grades"] + 1
    assert after["tolerance_segments"] == before["tolerance_segments"] + 1
    assert after["changes_today"] == before["changes_today"] + 1
    assert after["active_anneal_conditions"] == before["active_anneal_conditions"] + 1


def test_dashboard_inactive_grade_does_not_count_as_active(viewer_client, legacy_db):
    db, cleanup = legacy_db

    before = viewer_client.get("/api/param-console/dashboard").json()

    db.execute(
        text(
            "INSERT INTO steel_grades (standard, category, name, status, created_by, updated_by) "
            "VALUES ('PYTEST', 'PYTEST', 'PYTEST-GRADE-INACTIVE', '停用', 'pytest', 'pytest')"
        )
    )
    grade_id = db.execute(text("SELECT LAST_INSERT_ID()")).scalar_one()
    cleanup.append(("DELETE FROM steel_grades WHERE id = :gid", {"gid": grade_id}))
    db.commit()

    after = viewer_client.get("/api/param-console/dashboard").json()

    assert after["total_grades"] == before["total_grades"] + 1
    assert after["active_grades"] == before["active_grades"]
