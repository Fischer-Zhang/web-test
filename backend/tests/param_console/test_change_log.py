from __future__ import annotations

import pytest
from sqlalchemy import text

T1, T2 = "PYTEST_LOG_A", "PYTEST_LOG_B"


@pytest.fixture
def log(legacy_db):
    db, cleanup = legacy_db
    cleanup.append(("DELETE FROM change_log WHERE table_name LIKE 'PYTEST\\_LOG\\__'", {}))

    def _add(
        key: str,
        note: str = "",
        *,
        table: str = T1,
        action: str = "修改",
        by: str = "甲",
        at: str = "2026-03-05 10:00",
    ) -> None:
        db.execute(
            text(
                "INSERT INTO change_log"
                " (action_type, table_name, record_key, changed_by, change_note, changed_at)"
                " VALUES (:action, :table, :key, :by, :note, :at)"
            ),
            {"action": action, "table": table, "key": key, "by": by, "note": note, "at": at},
        )
        db.commit()

    return _add


def _keys(client, **params) -> list[str]:
    resp = client.get("/api/param-console/change-log", params={"table_name": [T1, T2], **params})
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["total"] == len(body["items"])
    return [i["record_key"] for i in body["items"]]


def test_requires_login(client):
    assert client.get("/api/param-console/change-log").status_code == 401


def test_newest_first_from_one_or_several_tables(viewer_client, log):
    log("older")
    log("newer", "第二筆", table=T2)
    assert _keys(viewer_client) == ["newer", "older"]
    assert _keys(viewer_client, table_name=T1) == ["older"]
    assert _keys(viewer_client, table_name="PYTEST_NO_SUCH_TABLE") == []
    item = viewer_client.get("/api/param-console/change-log", params={"table_name": T2}).json()["items"][0]
    assert (item["change_note"], item["changed_by"], item["action_type"]) == ("第二筆", "甲", "修改")


def test_one_record_with_its_parts_but_not_its_neighbours(viewer_client, log):
    for key in ("Z-01", "Z-01|冷抽最終品", "Z-012", "XZ-01", "Z_01"):
        log(key)
    assert _keys(viewer_client, record_key="Z-01") == ["Z-01|冷抽最終品", "Z-01"]
    # "_" is a character, not "any character".
    assert _keys(viewer_client, record_key="Z_01") == ["Z_01"]


def test_action_person_and_words(viewer_client, log):
    log("Z-1", "保溫溫度 原值 700->720", by="王小明")
    log("Z-2", "保溫時間 原值 50%->60%", by="王小明 (ming)", action="停用")
    log("Z-3", "保溫溫度 原值 500->600", by="李大華")
    assert _keys(viewer_client, action="停用") == ["Z-2"]
    # The same person, as this app and as Excel write the name.
    assert _keys(viewer_client, changed_by="王小明") == ["Z-2", "Z-1"]
    assert _keys(viewer_client, keyword="保溫") == ["Z-3", "Z-2", "Z-1"]
    # Every word, in the key or in the note.
    assert _keys(viewer_client, keyword="720 Z-1") == ["Z-1"]
    assert _keys(viewer_client, keyword="720 Z-3") == []
    assert _keys(viewer_client, keyword="50%") == ["Z-2"]


def test_days_are_whole_days(viewer_client, log):
    log("before", at="2026-03-04 23:59:59")
    log("start", at="2026-03-05 00:00:00")
    log("end", at="2026-03-06 23:59:59.900000")
    log("after", at="2026-03-07 00:00:00")
    assert _keys(viewer_client, date_from="2026-03-05", date_to="2026-03-06") == ["end", "start"]
    assert _keys(viewer_client, date_to="2026-03-04") == ["before"]
    assert (
        viewer_client.get("/api/param-console/change-log", params={"date_from": "yesterday"}).status_code
        == 422
    )


def test_pages(viewer_client, log):
    for n in range(5):
        log(f"Z-{n}")
    params = {"table_name": T1, "page": 2, "page_size": 2}
    body = viewer_client.get("/api/param-console/change-log", params=params).json()
    assert body["total"] == 5
    assert [i["record_key"] for i in body["items"]] == ["Z-2", "Z-1"]
