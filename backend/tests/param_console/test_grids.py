from __future__ import annotations

from uuid import uuid4

from sqlalchemy import text

CSRF_HEADERS = {"X-Requested-With": "web"}


def _unique_code(prefix: str) -> str:
    return f"{prefix}-{uuid4().hex[:8]}"


def test_schema_requires_login(client):
    resp = client.get("/api/param-console/grids/packing/schema")
    assert resp.status_code == 401


def test_list_grids_excludes_orphaned_anneal_std(viewer_client):
    resp = viewer_client.get("/api/param-console/grids")
    assert resp.status_code == 200
    codes = {item["grid_code"] for item in resp.json()}
    assert codes == {
        "anneal_cus",
        "bar_form",
        "coil_form",
        "corner_radius",
        "mls_defaults",
        "packing",
        "prop_items",
    }


def test_schema_returns_known_fields(viewer_client):
    resp = viewer_client.get("/api/param-console/grids/packing/schema")
    assert resp.status_code == 200
    body = resp.json()
    assert body["grid_code"] == "packing"
    names = [f["column_name"] for f in body["fields"]]
    assert names == ["code", "method_name", "note", "is_active", "updated_by", "updated_at"]
    code_field = next(f for f in body["fields"] if f["column_name"] == "code")
    assert code_field["is_key"] is True
    assert code_field["edit_mode"] == "NEW"


def test_schema_unknown_grid_code_404s(viewer_client):
    resp = viewer_client.get("/api/param-console/grids/no_such_grid/schema")
    assert resp.status_code == 404
    # The page shows this text as it is, so it names no table and no setting.
    assert resp.json()["detail"] == "找不到這個頁面，可能已經停用。"


def test_viewer_cannot_save(viewer_client, legacy_db):
    code = _unique_code("PK")
    resp = viewer_client.post(
        "/api/param-console/grids/packing",
        json={"rows": [{"is_new": True, "values": {"code": code, "method_name": "x", "is_active": "啟用"}}]},
        headers=CSRF_HEADERS,
    )
    assert resp.status_code == 403


def test_insert_missing_required_field_rejected(editor_client):
    code = _unique_code("PK")
    resp = editor_client.post(
        "/api/param-console/grids/packing",
        json={
            "rows": [
                {"is_new": True, "values": {"code": code, "method_name": "", "note": "", "is_active": "啟用"}}
            ]
        },
        headers=CSRF_HEADERS,
    )
    assert resp.status_code == 422
    assert "method_name" not in resp.json()["detail"]["errors"][0]  # message uses the Chinese label
    assert "包裝方式" in resp.json()["detail"]["errors"][0]


def test_insert_list_update_and_conflict_round_trip(editor_client, legacy_db):
    _, cleanup = legacy_db
    code = _unique_code("PK")
    cleanup.append(("DELETE FROM preset_packing_methods WHERE code = :c", {"c": code}))
    cleanup.append(("DELETE FROM change_log WHERE record_key = :c", {"c": code}))

    insert_resp = editor_client.post(
        "/api/param-console/grids/packing",
        json={
            "rows": [
                {
                    "is_new": True,
                    "values": {"code": code, "method_name": "初版", "note": "", "is_active": "啟用"},
                }
            ]
        },
        headers=CSRF_HEADERS,
    )
    assert insert_resp.status_code == 200
    assert insert_resp.json() == {"inserted": 1, "updated": 0, "warnings": []}

    list_resp = editor_client.get("/api/param-console/grids/packing")
    row = next(r for r in list_resp.json()["rows"] if r["code"] == code)
    assert row["method_name"] == "初版"
    assert row["_record_key"] == code

    # A second insert with the same key is a duplicate, not a validation error.
    dup_resp = editor_client.post(
        "/api/param-console/grids/packing",
        json={
            "rows": [
                {"is_new": True, "values": {"code": code, "method_name": "重複", "is_active": "啟用"}}
            ]
        },
        headers=CSRF_HEADERS,
    )
    assert dup_resp.status_code == 409
    assert dup_resp.json()["detail"]["duplicates"]

    # Update using the just-loaded row as the snapshot: succeeds.
    snapshot = {"code": row["code"], "method_name": row["method_name"], "is_active": row["is_active"]}
    update_resp = editor_client.post(
        "/api/param-console/grids/packing",
        json={
            "rows": [
                {
                    "is_new": False,
                    "values": {"code": code, "method_name": "改版", "is_active": "啟用"},
                    "snapshot": snapshot,
                }
            ]
        },
        headers=CSRF_HEADERS,
    )
    assert update_resp.status_code == 200
    assert update_resp.json() == {"inserted": 0, "updated": 1, "warnings": []}

    # Replaying the now-stale snapshot (same as before the update above) must
    # be rejected, not silently overwrite what the first update just wrote.
    conflict_resp = editor_client.post(
        "/api/param-console/grids/packing",
        json={
            "rows": [
                {
                    "is_new": False,
                    "values": {"code": code, "method_name": "第三個版本", "is_active": "啟用"},
                    "snapshot": snapshot,
                }
            ]
        },
        headers=CSRF_HEADERS,
    )
    assert conflict_resp.status_code == 409
    assert conflict_resp.json()["detail"]["conflicts"] == [code]

    log_resp = editor_client.get(
        "/api/param-console/change-log", params={"table_name": "preset_packing_methods"}
    )
    notes = [item["change_note"] for item in log_resp.json()["items"] if item["record_key"] == code]
    assert any("新增包裝方式" in n for n in notes)
    assert any("初版" in n and "改版" in n for n in notes)


def test_order_group_cross_field_validation(editor_client, legacy_db):
    _, cleanup = legacy_db
    cleanup.append(("DELETE FROM preset_bar_form WHERE dia_min_mm = 77 AND dia_max_mm = 11", {}))

    base_values = {
        "dia_min_mm": "77",
        "dia_max_mm": "11",  # min > max -> must fail the 'dia' order_group check
        "length_min_mm": "",
        "length_max_mm": "",
        "length_tol_minus_mm": "",
        "length_tol_plus_mm": "",
        "chamfer_min_mm": "",
        "chamfer_max_mm": "",
        "straightness_max": "",
        "twist_max": "",
        "waviness_max": "",
        "bundle_wt_min_kg": "",
        "bundle_wt_max_kg": "",
        "piece_wt_min_kg": "",
        "piece_wt_max_kg": "",
        "is_active": "啟用",
    }
    resp = editor_client.post(
        "/api/param-console/grids/bar_form",
        json={"rows": [{"is_new": True, "values": base_values}]},
        headers=CSRF_HEADERS,
    )
    assert resp.status_code == 422
    errors = resp.json()["detail"]["errors"]
    assert any("線径" in e and "不可大於" in e for e in errors)


def test_all_blank_new_row_is_silently_skipped(editor_client):
    """Matches VBA: a "新增" row where every Y/NEW field is still blank isn't
    really a new entry (e.g. an unused trailing row in the grid) -- it's
    skipped rather than rejected as "required field missing"."""
    resp = editor_client.post(
        "/api/param-console/grids/packing",
        json={"rows": [{"is_new": True, "values": {"code": "", "method_name": "", "is_active": ""}}]},
        headers=CSRF_HEADERS,
    )
    assert resp.status_code == 200
    assert resp.json() == {"inserted": 0, "updated": 0, "warnings": []}


def test_check_schema_rejects_bad_config(editor_client, legacy_db):
    """A console_grids row pointing at a table that doesn't exist should fail
    with a clear 500 + message, not a raw SQL error -- port of VBA
    GridEngine.CheckSchema's own defensive check."""
    db, cleanup = legacy_db
    bad_code = _unique_code("badgrid")
    db.execute(
        text(
            "INSERT INTO console_grids (grid_code, title, sheet_name, table_name, is_active) "
            "VALUES (:gc, '壞設定測試', :gc, 'table_that_does_not_exist', 1)"
        ),
        {"gc": bad_code},
    )
    cleanup.append(("DELETE FROM console_grids WHERE grid_code = :gc", {"gc": bad_code}))
    db.execute(
        text(
            "INSERT INTO console_fields (grid_code, column_name, label, data_type, edit_mode, is_key) "
            "VALUES (:gc, 'id', 'id', 'T', 'NEW', 1)"
        ),
        {"gc": bad_code},
    )
    cleanup.append(("DELETE FROM console_fields WHERE grid_code = :gc", {"gc": bad_code}))
    db.commit()

    resp = editor_client.get(f"/api/param-console/grids/{bad_code}/schema")
    assert resp.status_code == 500
    assert "table_that_does_not_exist" in resp.json()["detail"]
