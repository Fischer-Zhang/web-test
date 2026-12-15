from __future__ import annotations

from sqlalchemy import text


def test_overview_requires_login(client):
    resp = client.get("/api/overview")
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
    resp = viewer_client.get("/api/overview", params={"keyword": "PYTEST形狀"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["total"] == 1
    assert body["items"][0]["target"] == "PYTEST形狀"
    assert body["items"][0]["source_table"] == "tolerance_values"
    assert body["items"][0]["category"] == "尺寸公差"


def test_overview_no_keyword_returns_everything_paginated(viewer_client):
    resp = viewer_client.get("/api/overview", params={"page": 1, "page_size": 2})
    assert resp.status_code == 200
    body = resp.json()
    assert body["page"] == 1
    assert body["page_size"] == 2
    assert len(body["items"]) <= 2
    assert body["total"] >= len(body["items"])


def test_overview_keyword_with_no_match_returns_empty(viewer_client):
    resp = viewer_client.get("/api/overview", params={"keyword": "找不到的關鍵字PYTEST999"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["total"] == 0
    assert body["items"] == []
