from __future__ import annotations

from uuid import uuid4

CSRF_HEADERS = {"X-Requested-With": "web"}


def _unique_code(prefix: str) -> str:
    return f"{prefix}-{uuid4().hex[:8]}"


def _segment_payload(code: str, shape: str, size_gt: float, size_le: float, tol: float) -> dict:
    return {
        "code": code,
        "shape": shape,
        "shape_param": "測試參數",
        "size_gt": size_gt,
        "size_le": size_le,
        "values": [{"process_state": "冷抽中間品", "tol_minus": tol, "tol_plus": tol}],
    }


def _register_cleanup(cleanup: list, *codes: str) -> None:
    # legacy_db runs these in REVERSE of append order (see test_steel_grades.py
    # for the same convention): append parent-table cleanup first so reversal
    # deletes the tolerance_values children before the tolerance_segments
    # parent they have a foreign key on.
    placeholders = ", ".join(f":c{i}" for i in range(len(codes)))
    params = {f"c{i}": c for i, c in enumerate(codes)}
    cleanup.append((f"DELETE FROM tolerance_segments WHERE code IN ({placeholders})", params))
    cleanup.append(
        (
            f"DELETE FROM tolerance_values WHERE segment_id IN "
            f"(SELECT id FROM tolerance_segments WHERE code IN ({placeholders}))",
            params,
        )
    )
    cleanup.append((f"DELETE FROM change_log WHERE record_key IN ({placeholders})", params))


def test_list_requires_login(client):
    resp = client.get("/api/tolerances")
    assert resp.status_code == 401


def test_viewer_cannot_save(viewer_client):
    code = _unique_code("TOL")
    resp = viewer_client.put(
        "/api/tolerances",
        json={"segments": [_segment_payload(code, "測試形", 0, 3, 0.05)]},
        headers=CSRF_HEADERS,
    )
    assert resp.status_code == 403


def test_create_rejects_size_gt_not_below_size_le(editor_client):
    code = _unique_code("TOL")
    payload = _segment_payload(code, "測試形", 5, 5, 0.05)
    resp = editor_client.put("/api/tolerances", json={"segments": [payload]}, headers=CSRF_HEADERS)
    assert resp.status_code == 422
    assert any("尺寸下界" in e for e in resp.json()["detail"]["errors"])


def test_create_rejects_out_of_range_tolerance(editor_client):
    code = _unique_code("TOL")
    payload = _segment_payload(code, "測試形", 0, 3, 11)
    resp = editor_client.put("/api/tolerances", json={"segments": [payload]}, headers=CSRF_HEADERS)
    assert resp.status_code == 422
    assert any("0–10" in e for e in resp.json()["detail"]["errors"])


def test_create_rejects_duplicate_process_state(editor_client):
    code = _unique_code("TOL")
    payload = _segment_payload(code, "測試形", 0, 3, 0.05)
    payload["values"].append({"process_state": "冷抽中間品", "tol_minus": 0.1, "tol_plus": 0.1})
    resp = editor_client.put("/api/tolerances", json={"segments": [payload]}, headers=CSRF_HEADERS)
    assert resp.status_code == 422
    assert any("重複" in e for e in resp.json()["detail"]["errors"])


def test_create_update_and_stale_conflict_round_trip(editor_client, legacy_db):
    """Covers the exact bug found and fixed while building this phase: the
    SAME acting_user (editor_client always logs in as the same fixed
    display name) creates, then updates, a segment -- if updating only
    tolerance_values ever again silently fails to bump
    tolerance_segments.version (because `updated_by = acting_user` was a
    no-op the ORM optimised away), this round trip would miss the conflict
    below instead of correctly rejecting it.
    """
    _, cleanup = legacy_db
    code = _unique_code("TOL")
    _register_cleanup(cleanup, code)

    create_resp = editor_client.put(
        "/api/tolerances",
        json={"segments": [_segment_payload(code, "測試形", 0, 3, 0.05)]},
        headers=CSRF_HEADERS,
    )
    assert create_resp.status_code == 200
    assert create_resp.json() == {"inserted": 1, "updated": 0}

    list_resp = editor_client.get("/api/tolerances")
    seg = next(s for s in list_resp.json() if s["code"] == code)
    assert seg["version"] == 1

    update_payload = _segment_payload(code, "測試形", 0, 3, 0.09)
    update_payload["id"] = seg["id"]
    update_payload["version"] = seg["version"]
    update_resp = editor_client.put(
        "/api/tolerances", json={"segments": [update_payload]}, headers=CSRF_HEADERS
    )
    assert update_resp.status_code == 200
    assert update_resp.json() == {"inserted": 0, "updated": 1}

    list_resp2 = editor_client.get("/api/tolerances")
    seg2 = next(s for s in list_resp2.json() if s["code"] == code)
    assert seg2["version"] == 2  # must have bumped, not stayed at 1
    assert seg2["values"] == [{"process_state": "冷抽中間品", "tol_minus": 0.09, "tol_plus": 0.09}]

    # Replaying the now-stale version (1) must conflict, not silently overwrite.
    stale_payload = dict(update_payload)
    conflict_resp = editor_client.put(
        "/api/tolerances", json={"segments": [stale_payload]}, headers=CSRF_HEADERS
    )
    assert conflict_resp.status_code == 409
    assert conflict_resp.json()["detail"]["conflicts"] == [code]

    log_resp = editor_client.get("/api/change-log", params={"table_name": "tolerance_segments"})
    notes = [item["change_note"] for item in log_resp.json()["items"] if item["record_key"] == code]
    assert any("新增公差段" in n for n in notes)
    assert any("0.050" in n and "0.09" in n for n in notes)


def test_batch_all_or_nothing_one_stale_segment_blocks_everything(editor_client, legacy_db):
    _, cleanup = legacy_db
    code_a = _unique_code("TOL-A")
    code_b = _unique_code("TOL-B")
    _register_cleanup(cleanup, code_a, code_b)

    create_resp = editor_client.put(
        "/api/tolerances",
        json={
            "segments": [
                _segment_payload(code_a, "測試形批次", 0, 3, 0.05),
                _segment_payload(code_b, "測試形批次", 3, 6, 0.07),
            ]
        },
        headers=CSRF_HEADERS,
    )
    assert create_resp.status_code == 200
    rows = {
        s["code"]: s for s in editor_client.get("/api/tolerances").json() if s["code"] in (code_a, code_b)
    }
    seg_a, seg_b = rows[code_a], rows[code_b]

    # Someone else edits segment A first, bumping its version to 2.
    bump_a = _segment_payload(code_a, "測試形批次", 0, 3, 0.21)
    bump_a["id"] = seg_a["id"]
    bump_a["version"] = seg_a["version"]
    bump_resp = editor_client.put("/api/tolerances", json={"segments": [bump_a]}, headers=CSRF_HEADERS)
    assert bump_resp.status_code == 200

    # Now a batch save still believes A is at the OLD version, and also
    # touches B (which is still fresh) -- the whole batch must be rejected,
    # and B's change must NOT persist either.
    stale_a = _segment_payload(code_a, "測試形批次", 0, 3, 0.31)
    stale_a["id"] = seg_a["id"]
    stale_a["version"] = seg_a["version"]  # stale on purpose
    fresh_b = _segment_payload(code_b, "測試形批次", 3, 6, 0.33)
    fresh_b["id"] = seg_b["id"]
    fresh_b["version"] = seg_b["version"]

    batch_resp = editor_client.put(
        "/api/tolerances", json={"segments": [stale_a, fresh_b]}, headers=CSRF_HEADERS
    )
    assert batch_resp.status_code == 409
    assert batch_resp.json()["detail"]["conflicts"] == [code_a]

    rows_after = {
        s["code"]: s for s in editor_client.get("/api/tolerances").json() if s["code"] in (code_a, code_b)
    }
    # B must be completely untouched by the rejected batch.
    assert rows_after[code_b]["values"][0]["tol_minus"] == 0.07
    assert rows_after[code_b]["version"] == seg_b["version"]


def test_update_with_no_actual_changes_is_a_noop(editor_client, legacy_db):
    _, cleanup = legacy_db
    code = _unique_code("TOL")
    _register_cleanup(cleanup, code)

    payload = _segment_payload(code, "測試形", 0, 3, 0.05)
    create_resp = editor_client.put("/api/tolerances", json={"segments": [payload]}, headers=CSRF_HEADERS)
    assert create_resp.status_code == 200

    seg = next(s for s in editor_client.get("/api/tolerances").json() if s["code"] == code)
    same_payload = dict(payload)
    same_payload["id"] = seg["id"]
    same_payload["version"] = seg["version"]
    resp = editor_client.put("/api/tolerances", json={"segments": [same_payload]}, headers=CSRF_HEADERS)
    assert resp.status_code == 200
    assert resp.json() == {"inserted": 0, "updated": 0}

    seg_after = next(s for s in editor_client.get("/api/tolerances").json() if s["code"] == code)
    assert seg_after["version"] == 1  # unchanged -- nothing was actually different


def test_duplicate_segment_on_create_is_a_clean_conflict(editor_client, legacy_db):
    _, cleanup = legacy_db
    code1 = _unique_code("TOL")
    code2 = _unique_code("TOL")
    _register_cleanup(cleanup, code1, code2)

    shape = _unique_code("SHAPE")
    first = editor_client.put(
        "/api/tolerances",
        json={"segments": [_segment_payload(code1, shape, 0, 3, 0.05)]},
        headers=CSRF_HEADERS,
    )
    assert first.status_code == 200

    # Same (shape, shape_param, size_gt) as the first segment -> violates
    # tolerance_segments' real UNIQUE constraint, even with a different code.
    dup = editor_client.put(
        "/api/tolerances",
        json={"segments": [_segment_payload(code2, shape, 0, 3, 0.09)]},
        headers=CSRF_HEADERS,
    )
    assert dup.status_code == 409
    assert dup.json()["detail"]["duplicates"]


def test_create_rejects_code_over_16_chars(editor_client):
    """code/shape/shape_param are all VARCHAR(16) -- without this check the
    request would 500 with an uncaught DataError at db.flush() instead of a
    clean 422 (found during adversarial review of this phase)."""
    payload = _segment_payload("X" * 17, "測試形", 0, 3, 0.05)
    resp = editor_client.put("/api/tolerances", json={"segments": [payload]}, headers=CSRF_HEADERS)
    assert resp.status_code == 422
    assert any("16 個字" in e for e in resp.json()["detail"]["errors"])


def test_create_rejects_size_with_too_many_decimals(editor_client):
    """size_gt/size_le are DECIMAL(7,2) -- a 3rd decimal place would
    otherwise only fail inside db.flush() as an uncaught DataError."""
    code = _unique_code("TOL")
    payload = _segment_payload(code, "測試形", 0.001, 3, 0.05)
    resp = editor_client.put("/api/tolerances", json={"segments": [payload]}, headers=CSRF_HEADERS)
    assert resp.status_code == 422
    assert any("2 位小數" in e for e in resp.json()["detail"]["errors"])


def test_duplicate_id_in_same_batch_is_rejected(editor_client, legacy_db):
    """Without this check, the same id appearing twice in one batch would
    pass the version check both times (mutation is deferred) and queue two
    edits against the same ORM object -- the second would silently
    overwrite the first's changes instead of being rejected cleanly."""
    _, cleanup = legacy_db
    code = _unique_code("TOL")
    _register_cleanup(cleanup, code)

    create_resp = editor_client.put(
        "/api/tolerances",
        json={"segments": [_segment_payload(code, "測試形", 0, 3, 0.05)]},
        headers=CSRF_HEADERS,
    )
    seg = next(s for s in editor_client.get("/api/tolerances").json() if s["code"] == code)

    edit_a = _segment_payload(code, "測試形", 0, 3, 0.11)
    edit_a["id"] = seg["id"]
    edit_a["version"] = seg["version"]
    edit_b = _segment_payload(code, "測試形", 0, 3, 0.22)
    edit_b["id"] = seg["id"]
    edit_b["version"] = seg["version"]

    resp = editor_client.put(
        "/api/tolerances", json={"segments": [edit_a, edit_b]}, headers=CSRF_HEADERS
    )
    assert resp.status_code == 422
    assert any("重複出現" in e for e in resp.json()["detail"]["errors"])

    # Nothing from the rejected batch should have been applied.
    seg_after = next(s for s in editor_client.get("/api/tolerances").json() if s["code"] == code)
    assert seg_after["version"] == seg["version"]
    assert create_resp.status_code == 200
