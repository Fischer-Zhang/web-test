from __future__ import annotations

from sqlalchemy import text


def test_change_log_requires_login(client):
    resp = client.get("/api/change-log")
    assert resp.status_code == 401


def test_change_log_lists_newest_first_and_filters_by_table(viewer_client, legacy_db):
    db, cleanup = legacy_db

    db.execute(
        text(
            "INSERT INTO change_log (action_type, table_name, record_key, changed_by, change_note) "
            "VALUES ('新增', 'PYTEST_TABLE', 'PYTEST-OLDER', 'pytest', '第一筆')"
        )
    )
    db.execute(
        text(
            "INSERT INTO change_log (action_type, table_name, record_key, changed_by, change_note) "
            "VALUES ('修改', 'PYTEST_TABLE', 'PYTEST-NEWER', 'pytest', '第二筆')"
        )
    )
    cleanup.append(("DELETE FROM change_log WHERE table_name = 'PYTEST_TABLE'", {}))
    db.commit()

    resp = viewer_client.get("/api/change-log", params={"table_name": "PYTEST_TABLE"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["total"] == 2
    # id DESC -> whichever was inserted last (PYTEST-NEWER) comes first.
    assert [row["record_key"] for row in body["items"]] == ["PYTEST-NEWER", "PYTEST-OLDER"]
    assert body["items"][0]["change_note"] == "第二筆"


def test_change_log_filter_excludes_other_tables(viewer_client, legacy_db):
    db, cleanup = legacy_db
    db.execute(
        text(
            "INSERT INTO change_log (action_type, table_name, record_key, changed_by) "
            "VALUES ('新增', 'PYTEST_OTHER_TABLE', 'X', 'pytest')"
        )
    )
    cleanup.append(("DELETE FROM change_log WHERE table_name = 'PYTEST_OTHER_TABLE'", {}))
    db.commit()

    resp = viewer_client.get("/api/change-log", params={"table_name": "PYTEST_TABLE_DOES_NOT_EXIST"})
    assert resp.status_code == 200
    assert resp.json()["total"] == 0
