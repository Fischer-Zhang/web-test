from __future__ import annotations

import threading
from uuid import uuid4

import pytest
from sqlalchemy import text

from app.db.session import SessionLocal
from app.features.param_console.schemas.tolerance import (
    ToleranceSegmentDelete,
    ToleranceSegmentSaveItem,
    ToleranceValueInput,
)
from app.features.param_console.services.tolerances import save_tolerances
from app.services.save_errors import SaveConflictError, SaveValidationError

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
    # Values are logged under "代碼|製程".
    cleanup.append(
        (f"DELETE FROM change_log WHERE SUBSTRING_INDEX(record_key, '|', 1) IN ({placeholders})", params)
    )


def _log(client, table: str, record_key: str) -> list[tuple[str, str]]:
    """(action, note) pairs, oldest first."""
    params = {"table_name": table, "page_size": 200}
    items = client.get("/api/param-console/change-log", params=params).json()["items"]
    return [(i["action_type"], i["change_note"]) for i in reversed(items) if i["record_key"] == record_key]


def test_list_requires_login(client):
    resp = client.get("/api/param-console/tolerances")
    assert resp.status_code == 401


def test_viewer_cannot_save(viewer_client):
    code = _unique_code("TOL")
    resp = viewer_client.put(
        "/api/param-console/tolerances",
        json={"segments": [_segment_payload(code, "測試形", 0, 3, 0.05)]},
        headers=CSRF_HEADERS,
    )
    assert resp.status_code == 403


def test_create_rejects_size_gt_not_below_size_le(editor_client):
    code = _unique_code("TOL")
    payload = _segment_payload(code, "測試形", 5, 5, 0.05)
    resp = editor_client.put(
        "/api/param-console/tolerances", json={"segments": [payload]}, headers=CSRF_HEADERS
    )
    assert resp.status_code == 422
    assert any("尺寸下界" in e for e in resp.json()["detail"]["errors"])


def test_create_rejects_out_of_range_tolerance(editor_client):
    code = _unique_code("TOL")
    payload = _segment_payload(code, "測試形", 0, 3, 11)
    resp = editor_client.put(
        "/api/param-console/tolerances", json={"segments": [payload]}, headers=CSRF_HEADERS
    )
    assert resp.status_code == 422
    assert any("0–10" in e for e in resp.json()["detail"]["errors"])


def test_create_rejects_duplicate_process_state(editor_client):
    code = _unique_code("TOL")
    payload = _segment_payload(code, "測試形", 0, 3, 0.05)
    payload["values"].append({"process_state": "冷抽中間品", "tol_minus": 0.1, "tol_plus": 0.1})
    resp = editor_client.put(
        "/api/param-console/tolerances", json={"segments": [payload]}, headers=CSRF_HEADERS
    )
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
        "/api/param-console/tolerances",
        json={"segments": [_segment_payload(code, "測試形", 0, 3, 0.05)]},
        headers=CSRF_HEADERS,
    )
    assert create_resp.status_code == 200
    assert create_resp.json() == {"inserted": 1, "updated": 0, "deleted": 0}

    list_resp = editor_client.get("/api/param-console/tolerances")
    seg = next(s for s in list_resp.json() if s["code"] == code)
    assert seg["version"] == 1

    update_payload = _segment_payload(code, "測試形", 0, 3, 0.09)
    update_payload["id"] = seg["id"]
    update_payload["version"] = seg["version"]
    update_resp = editor_client.put(
        "/api/param-console/tolerances", json={"segments": [update_payload]}, headers=CSRF_HEADERS
    )
    assert update_resp.status_code == 200
    assert update_resp.json() == {"inserted": 0, "updated": 1, "deleted": 0}

    list_resp2 = editor_client.get("/api/param-console/tolerances")
    seg2 = next(s for s in list_resp2.json() if s["code"] == code)
    assert seg2["version"] == 2  # must have bumped, not stayed at 1
    assert seg2["values"] == [{"process_state": "冷抽中間品", "tol_minus": 0.09, "tol_plus": 0.09}]

    # Replaying the now-stale version (1) must conflict, not silently overwrite.
    stale_payload = dict(update_payload)
    conflict_resp = editor_client.put(
        "/api/param-console/tolerances", json={"segments": [stale_payload]}, headers=CSRF_HEADERS
    )
    assert conflict_resp.status_code == 409
    assert conflict_resp.json()["detail"]["conflicts"] == [code]

    # One row per tolerance, in the wording and under the key Excel uses.
    assert _log(editor_client, "tolerance_segments", code) == [
        ("新增", "新增公差段：測試形／測試參數 0–3；冷抽中間品 -0.05/+0.05")
    ]
    assert _log(editor_client, "tolerance_values", f"{code}|冷抽中間品") == [
        ("修改", "下限(-) 原值 0.05->0.09"),
        ("修改", "上限(+) 原值 0.05->0.09"),
    ]


def test_batch_all_or_nothing_one_stale_segment_blocks_everything(editor_client, legacy_db):
    _, cleanup = legacy_db
    code_a = _unique_code("TOL-A")
    code_b = _unique_code("TOL-B")
    _register_cleanup(cleanup, code_a, code_b)

    create_resp = editor_client.put(
        "/api/param-console/tolerances",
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
        s["code"]: s
        for s in editor_client.get("/api/param-console/tolerances").json()
        if s["code"] in (code_a, code_b)
    }
    seg_a, seg_b = rows[code_a], rows[code_b]

    # Someone else edits segment A first, bumping its version to 2.
    bump_a = _segment_payload(code_a, "測試形批次", 0, 3, 0.21)
    bump_a["id"] = seg_a["id"]
    bump_a["version"] = seg_a["version"]
    bump_resp = editor_client.put(
        "/api/param-console/tolerances", json={"segments": [bump_a]}, headers=CSRF_HEADERS
    )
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
        "/api/param-console/tolerances", json={"segments": [stale_a, fresh_b]}, headers=CSRF_HEADERS
    )
    assert batch_resp.status_code == 409
    assert batch_resp.json()["detail"]["conflicts"] == [code_a]

    rows_after = {
        s["code"]: s
        for s in editor_client.get("/api/param-console/tolerances").json()
        if s["code"] in (code_a, code_b)
    }
    # B must be completely untouched by the rejected batch.
    assert rows_after[code_b]["values"][0]["tol_minus"] == 0.07
    assert rows_after[code_b]["version"] == seg_b["version"]


def test_update_with_no_actual_changes_is_a_noop(editor_client, legacy_db):
    _, cleanup = legacy_db
    code = _unique_code("TOL")
    _register_cleanup(cleanup, code)

    payload = _segment_payload(code, "測試形", 0, 3, 0.05)
    create_resp = editor_client.put(
        "/api/param-console/tolerances", json={"segments": [payload]}, headers=CSRF_HEADERS
    )
    assert create_resp.status_code == 200

    seg = next(s for s in editor_client.get("/api/param-console/tolerances").json() if s["code"] == code)
    same_payload = dict(payload)
    same_payload["id"] = seg["id"]
    same_payload["version"] = seg["version"]
    resp = editor_client.put(
        "/api/param-console/tolerances", json={"segments": [same_payload]}, headers=CSRF_HEADERS
    )
    assert resp.status_code == 200
    assert resp.json() == {"inserted": 0, "updated": 0, "deleted": 0}

    seg_after = next(
        s for s in editor_client.get("/api/param-console/tolerances").json() if s["code"] == code
    )
    assert seg_after["version"] == 1  # unchanged -- nothing was actually different


def test_segment_with_a_taken_range_names_the_other_one(editor_client, legacy_db):
    _, cleanup = legacy_db
    code1 = _unique_code("TOL")
    code2 = _unique_code("TOL")
    _register_cleanup(cleanup, code1, code2)

    shape = _unique_code("SHAPE")
    first = editor_client.put(
        "/api/param-console/tolerances",
        json={"segments": [_segment_payload(code1, shape, 0, 3, 0.05)]},
        headers=CSRF_HEADERS,
    )
    assert first.status_code == 200

    # Same (shape, shape_param, size_gt) as the first segment -> would violate
    # tolerance_segments' real UNIQUE constraint, even with a different code.
    # Found before writing, so the message can say which segment is there.
    dup = editor_client.put(
        "/api/param-console/tolerances",
        json={"segments": [_segment_payload(code2, shape, 0, 3, 0.09)]},
        headers=CSRF_HEADERS,
    )
    assert dup.status_code == 422
    (error,) = dup.json()["detail"]["errors"]
    assert code1 in error and code2 in error and "重疊" in error


def test_create_rejects_code_over_16_chars(editor_client):
    """code/shape/shape_param are all VARCHAR(16) -- without this check the
    request would 500 with an uncaught DataError at db.flush() instead of a
    clean 422 (found during adversarial review of this phase)."""
    payload = _segment_payload("X" * 17, "測試形", 0, 3, 0.05)
    resp = editor_client.put(
        "/api/param-console/tolerances", json={"segments": [payload]}, headers=CSRF_HEADERS
    )
    assert resp.status_code == 422
    assert any("16 個字" in e for e in resp.json()["detail"]["errors"])


def test_create_rejects_size_with_too_many_decimals(editor_client):
    """size_gt/size_le are DECIMAL(7,2) -- a 3rd decimal place would
    otherwise only fail inside db.flush() as an uncaught DataError."""
    code = _unique_code("TOL")
    payload = _segment_payload(code, "測試形", 0.001, 3, 0.05)
    resp = editor_client.put(
        "/api/param-console/tolerances", json={"segments": [payload]}, headers=CSRF_HEADERS
    )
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
        "/api/param-console/tolerances",
        json={"segments": [_segment_payload(code, "測試形", 0, 3, 0.05)]},
        headers=CSRF_HEADERS,
    )
    seg = next(s for s in editor_client.get("/api/param-console/tolerances").json() if s["code"] == code)

    edit_a = _segment_payload(code, "測試形", 0, 3, 0.11)
    edit_a["id"] = seg["id"]
    edit_a["version"] = seg["version"]
    edit_b = _segment_payload(code, "測試形", 0, 3, 0.22)
    edit_b["id"] = seg["id"]
    edit_b["version"] = seg["version"]

    resp = editor_client.put(
        "/api/param-console/tolerances", json={"segments": [edit_a, edit_b]}, headers=CSRF_HEADERS
    )
    assert resp.status_code == 422
    assert any("重複出現" in e for e in resp.json()["detail"]["errors"])

    # Nothing from the rejected batch should have been applied.
    seg_after = next(
        s for s in editor_client.get("/api/param-console/tolerances").json() if s["code"] == code
    )
    assert seg_after["version"] == seg["version"]
    assert create_resp.status_code == 200


# ---------------------------------------------------------------------------
# Range overlap + "insert a split point" (see the module docstring of
# services/tolerances.py). Every test below uses its own unique shape, so
# it forms its own (shape, shape_param) group and can't be disturbed by -- or
# disturb -- the seed data or another test.
# ---------------------------------------------------------------------------

_STATES = ("冷抽中間品", "輕冷抽中間品", "冷抽最終品")


def _put(client, *segments: dict):
    return client.put(
        "/api/param-console/tolerances", json={"segments": list(segments)}, headers=CSRF_HEADERS
    )


def _find(client, code: str) -> dict:
    return next(s for s in client.get("/api/param-console/tolerances").json() if s["code"] == code)


def _exists(client, code: str) -> bool:
    return any(s["code"] == code for s in client.get("/api/param-console/tolerances").json())


def _edit_of(seg: dict, **changes) -> dict:
    """The payload the front end sends for an existing segment: its current
    state (id + version included) with `changes` applied on top."""
    payload = {
        "id": seg["id"],
        "version": seg["version"],
        "code": seg["code"],
        "shape": seg["shape"],
        "shape_param": seg["shape_param"],
        "size_gt": seg["size_gt"],
        "size_le": seg["size_le"],
        "values": seg["values"],
    }
    payload.update(changes)
    return payload


def _insert_raw_segment(db, code: str, shape: str, size_gt: float, size_le: float) -> None:
    """Straight into the table, bypassing the API -- how overlapping rows that
    pre-date the overlap check (or were written by the Excel side) would look."""
    db.execute(
        text(
            "INSERT INTO tolerance_segments"
            " (code, shape, shape_param, size_gt, size_le, created_by, updated_by)"
            " VALUES (:code, :shape, '測試參數', :gt, :le, 'test', 'test')"
        ),
        {"code": code, "shape": shape, "gt": size_gt, "le": size_le},
    )
    db.execute(
        text(
            "INSERT INTO tolerance_values (segment_id, process_state, tol_minus, tol_plus)"
            " SELECT id, '冷抽中間品', 0.05, 0.05 FROM tolerance_segments WHERE code = :code"
        ),
        {"code": code},
    )


def test_new_segment_overlapping_an_existing_one_is_rejected(editor_client, legacy_db):
    _, cleanup = legacy_db
    code_a, code_b = _unique_code("TOL-A"), _unique_code("TOL-B")
    _register_cleanup(cleanup, code_a, code_b)
    shape = _unique_code("SHAPE")

    assert _put(editor_client, _segment_payload(code_a, shape, 0, 3, 0.05)).status_code == 200

    # (1, 4] starts inside (0, 3]. Its lower bound differs, so the table's own
    # UNIQUE (shape, shape_param, size_gt) key would have let it straight in.
    resp = _put(editor_client, _segment_payload(code_b, shape, 1, 4, 0.05))
    assert resp.status_code == 422
    errors = resp.json()["detail"]["errors"]
    assert any(code_b in e and code_a in e and "重疊" in e for e in errors), errors
    assert not _exists(editor_client, code_b)


def test_adjacent_ranges_and_other_groups_are_not_overlaps(editor_client, legacy_db):
    _, cleanup = legacy_db
    codes = [_unique_code("TOL") for _ in range(4)]
    _register_cleanup(cleanup, *codes)
    shape, other_shape = _unique_code("SHAPE"), _unique_code("SHAPE")

    other_param = _segment_payload(codes[3], shape, 0, 3, 0.05)
    other_param["shape_param"] = "另一個參數"
    resp = _put(
        editor_client,
        _segment_payload(codes[0], shape, 0, 3, 0.05),
        # (3, 6] only touches (0, 3] at the shared boundary: ranges are
        # (size_gt, size_le], so 3 belongs to the first segment alone.
        _segment_payload(codes[1], shape, 3, 6, 0.05),
        # Same range, different shape / different param => different group.
        _segment_payload(codes[2], other_shape, 0, 3, 0.05),
        other_param,
    )
    assert resp.status_code == 200, resp.json()
    assert resp.json() == {"inserted": 4, "updated": 0, "deleted": 0}


def test_two_new_segments_overlapping_each_other_in_one_batch_are_rejected(editor_client, legacy_db):
    _, cleanup = legacy_db
    code_a, code_b = _unique_code("TOL-A"), _unique_code("TOL-B")
    _register_cleanup(cleanup, code_a, code_b)
    shape = _unique_code("SHAPE")

    resp = _put(
        editor_client,
        _segment_payload(code_a, shape, 0, 3, 0.05),
        _segment_payload(code_b, shape, 2, 5, 0.05),
    )
    assert resp.status_code == 422
    errors = resp.json()["detail"]["errors"]
    assert len(errors) == 1, errors  # the pair is reported once, not once per side
    assert code_a in errors[0] and code_b in errors[0]
    assert not _exists(editor_client, code_a) and not _exists(editor_client, code_b)


def test_extending_a_range_into_its_neighbour_is_rejected_and_changes_nothing(editor_client, legacy_db):
    _, cleanup = legacy_db
    code_a, code_b = _unique_code("TOL-A"), _unique_code("TOL-B")
    _register_cleanup(cleanup, code_a, code_b)
    shape = _unique_code("SHAPE")
    assert (
        _put(
            editor_client,
            _segment_payload(code_a, shape, 0, 3, 0.05),
            _segment_payload(code_b, shape, 3, 6, 0.07),
        ).status_code
        == 200
    )
    seg_a = _find(editor_client, code_a)

    resp = _put(editor_client, _edit_of(seg_a, size_le=4))
    assert resp.status_code == 422
    assert any(code_a in e and code_b in e and "重疊" in e for e in resp.json()["detail"]["errors"])

    after = _find(editor_client, code_a)
    assert after["size_le"] == 3 and after["version"] == seg_a["version"]


def test_splitting_a_segment_is_one_atomic_batch(editor_client, legacy_db):
    """What the "insert a split point" dialog sends: the existing segment
    shrinks to the lower half (same id, current version), and one new segment
    carries the upper half with the same tolerance values. Neighbours are
    untouched."""
    _, cleanup = legacy_db
    code_a, code_b, code_new = _unique_code("TOL-A"), _unique_code("TOL-B"), _unique_code("TOL-N")
    _register_cleanup(cleanup, code_a, code_b, code_new)
    shape = _unique_code("SHAPE")

    seg_a_payload = _segment_payload(code_a, shape, 0, 3, 0.05)
    seg_a_payload["values"] = [
        {"process_state": "冷抽中間品", "tol_minus": 0.0, "tol_plus": 0.1},
        {"process_state": "冷抽最終品", "tol_minus": 0.03, "tol_plus": 0.0},
        {"process_state": "輕冷抽中間品", "tol_minus": 0.025, "tol_plus": 0.05},
    ]
    assert _put(editor_client, seg_a_payload, _segment_payload(code_b, shape, 3, 6, 0.07)).status_code == 200
    seg_a, seg_b = _find(editor_client, code_a), _find(editor_client, code_b)

    new_payload = _segment_payload(code_new, shape, 1.5, 3, 0.0)
    new_payload["values"] = seg_a["values"]  # copied from the segment being cut
    resp = _put(editor_client, _edit_of(seg_a, size_le=1.5), new_payload)
    assert resp.status_code == 200, resp.json()
    assert resp.json() == {"inserted": 1, "updated": 1, "deleted": 0}

    lower, upper, untouched = (_find(editor_client, c) for c in (code_a, code_new, code_b))
    assert (lower["size_gt"], lower["size_le"]) == (0, 1.5)
    assert (upper["size_gt"], upper["size_le"]) == (1.5, 3)
    assert lower["version"] == seg_a["version"] + 1  # the cut segment's lock moved on
    assert upper["version"] == 1
    assert untouched["version"] == seg_b["version"]
    assert (untouched["size_gt"], untouched["size_le"]) == (3, 6)

    def by_state(seg: dict) -> dict:
        return {v["process_state"]: (v["tol_minus"], v["tol_plus"]) for v in seg["values"]}

    assert set(by_state(upper)) == set(_STATES)
    assert by_state(upper) == by_state(lower) == by_state(seg_a)

    log = editor_client.get(
        "/api/param-console/change-log", params={"table_name": "tolerance_segments"}
    ).json()["items"]
    notes_a = [i["change_note"] for i in log if i["record_key"] == code_a and i["action_type"] == "修改"]
    notes_new = [i["change_note"] for i in log if i["record_key"] == code_new]
    assert any("尺寸上界" in n and "1.5" in n for n in notes_a), notes_a
    assert any("新增公差段" in n for n in notes_new), notes_new


def test_split_batch_with_a_stale_segment_writes_nothing(editor_client, legacy_db):
    _, cleanup = legacy_db
    code_a, code_new = _unique_code("TOL-A"), _unique_code("TOL-N")
    _register_cleanup(cleanup, code_a, code_new)
    shape = _unique_code("SHAPE")
    assert _put(editor_client, _segment_payload(code_a, shape, 0, 3, 0.05)).status_code == 200
    seg_a = _find(editor_client, code_a)

    # Someone else edits segment A's values first, so A moves to version 2.
    other_users_values = [{"process_state": "冷抽中間品", "tol_minus": 0.09, "tol_plus": 0.09}]
    bump = _put(editor_client, _edit_of(seg_a, values=other_users_values))
    assert bump.status_code == 200

    # The split was prepared against version 1 -> must be refused as a whole.
    resp = _put(
        editor_client,
        _edit_of(seg_a, size_le=1.5),
        _segment_payload(code_new, shape, 1.5, 3, 0.05),
    )
    assert resp.status_code == 409
    assert resp.json()["detail"]["conflicts"] == [code_a]

    assert not _exists(editor_client, code_new)
    after = _find(editor_client, code_a)
    assert after["size_le"] == 3 and after["version"] == seg_a["version"] + 1


def test_pre_existing_overlap_does_not_block_a_value_only_edit(editor_client, legacy_db):
    db, cleanup = legacy_db
    code_a, code_b = _unique_code("TOL-A"), _unique_code("TOL-B")
    _register_cleanup(cleanup, code_a, code_b)
    shape = _unique_code("SHAPE")
    _insert_raw_segment(db, code_a, shape, 0, 3)
    _insert_raw_segment(db, code_b, shape, 1, 4)  # overlaps A, but it's already in the data
    db.commit()

    seg_a, seg_b = _find(editor_client, code_a), _find(editor_client, code_b)
    new_values = [{"process_state": "冷抽中間品", "tol_minus": 0.09, "tol_plus": 0.09}]
    resp = _put(editor_client, _edit_of(seg_a, values=new_values))
    assert resp.status_code == 200, resp.json()
    assert resp.json() == {"inserted": 0, "updated": 1, "deleted": 0}

    # ...but moving a range so that it still overlaps its neighbour is refused.
    resp = _put(editor_client, _edit_of(seg_b, size_le=5))
    assert resp.status_code == 422
    assert any("重疊" in e for e in resp.json()["detail"]["errors"])


def _race_two_saves(
    shape: str,
    codes: tuple[str, str],
    spans: tuple[tuple[float, float], tuple[float, float]],
) -> dict[str, str]:
    """Two saves, each adding one segment to the same group, released at the
    same instant. Returns each one's outcome."""
    barrier = threading.Barrier(2)
    outcomes: dict[str, str] = {}

    def attempt(name: str, code: str, size_gt: float, size_le: float) -> None:
        item = ToleranceSegmentSaveItem(
            code=code,
            shape=shape,
            shape_param="測試參數",
            size_gt=size_gt,
            size_le=size_le,
            values=[ToleranceValueInput(process_state="冷抽中間品", tol_minus=0.05, tol_plus=0.05)],
        )
        with SessionLocal() as db:
            barrier.wait(timeout=5)
            try:
                save_tolerances(db, [item], acting_user=name)
                outcomes[name] = "saved"
            except SaveValidationError:
                outcomes[name] = "overlap"
            except SaveConflictError:
                outcomes[name] = "conflict"
            except Exception as exc:  # surfaced by the assertions below
                outcomes[name] = f"unexpected: {exc!r}"

    threads = [
        threading.Thread(target=attempt, args=("one", codes[0], *spans[0])),
        threading.Thread(target=attempt, args=("two", codes[1], *spans[1])),
    ]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=20)
    assert not any(t.is_alive() for t in threads), "a save hung"
    return outcomes


def test_concurrent_saves_cannot_both_add_overlapping_ranges_to_one_group(legacy_db):
    """Each save's range is fine against what is already stored; the two only
    overlap *each other*, and neither can see the other's uncommitted row
    through an ordinary read. Exactly one may commit. Depending on timing the
    loser either runs its check after the winner committed (clean overlap
    error) or the two end up waiting on each other and InnoDB aborts one as a
    deadlock victim (reported as a 409) -- both are fine, committing both is
    not. Run with and without an existing row in the group, since an empty
    group is locked differently (gap locks only).
    """
    db, cleanup = legacy_db
    for with_existing_row in (True, True, True, False, False, False):
        shape = _unique_code("SHAPE")
        anchor, code_one, code_two = _unique_code("ANC"), _unique_code("R1"), _unique_code("R2")
        _register_cleanup(cleanup, anchor, code_one, code_two)
        if with_existing_row:
            _insert_raw_segment(db, anchor, shape, 100, 200)
            db.commit()

        outcomes = _race_two_saves(shape, (code_one, code_two), ((0, 3), (2, 5)))
        assert sorted(outcomes.values()).count("saved") == 1, outcomes
        assert set(outcomes.values()) <= {"saved", "overlap", "conflict"}, outcomes

        stored = db.execute(
            text("SELECT code FROM tolerance_segments WHERE shape = :s AND code IN (:a, :b)"),
            {"s": shape, "a": code_one, "b": code_two},
        ).all()
        db.commit()  # end this read's snapshot so the next round sees fresh data
        assert len(stored) == 1, f"both overlapping segments were committed: {stored}"


# ---------------------------------------------------------------------------
# Messages say which segment and which box
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("changes", "expected", "columns"),
    [
        ({"size_gt": None}, "尺寸下界 不可空白", ["size_gt"]),
        ({"size_le": 100000}, "尺寸上界 必須介於 0–99999.99", ["size_le"]),
        ({"shape": " "}, "形狀 不可空白", ["shape"]),
        ({"values": []}, "至少要填一個製程狀態的公差值", []),
        (
            {"values": [{"process_state": "冷抽中間品", "tol_minus": None, "tol_plus": 0.1}]},
            "冷抽中間品 公差(-) 不可空白",
            ["冷抽中間品.tol_minus"],
        ),
        (
            {"values": [{"process_state": "冷抽中間品", "tol_minus": 0.1, "tol_plus": 0.1234}]},
            "冷抽中間品 公差(+) 最多只能有 3 位小數",
            ["冷抽中間品.tol_plus"],
        ),
    ],
)
def test_problems_name_the_segment_and_the_box(editor_client, changes, expected, columns):
    code = _unique_code("TOL")
    resp = _put(editor_client, {**_segment_payload(code, _unique_code("SHAPE"), 0, 3, 0.05), **changes})
    assert resp.status_code == 422, resp.text
    assert resp.json()["detail"] == {
        "errors": [f"‧{code}：{expected}"],
        "issues": [{"row": 0, "columns": columns, "message": expected}],
    }


def test_a_new_segment_without_a_code_is_counted_among_the_new_ones(editor_client):
    first = _segment_payload(_unique_code("TOL"), _unique_code("SHAPE"), 0, 3, 0.05)
    second = _segment_payload("", _unique_code("SHAPE"), 0, 3, 0.05)
    resp = _put(editor_client, first, second)
    assert resp.status_code == 422
    assert resp.json()["detail"]["errors"] == ["‧新增的第 2 段：代碼 不可空白"]


def test_taken_code_names_the_segment_that_has_it(editor_client, legacy_db):
    _, cleanup = legacy_db
    code = _unique_code("TOL")
    _register_cleanup(cleanup, code)
    shape, other_shape = _unique_code("SHAPE"), _unique_code("SHAPE")
    assert _put(editor_client, _segment_payload(code, shape, 0, 3, 0.05)).status_code == 200

    resp = _put(editor_client, _segment_payload(code.lower(), other_shape, 0, 3, 0.05))
    assert resp.status_code == 422
    (error,) = resp.json()["detail"]["errors"]
    assert f"代碼已經用在另一段（{shape}／測試參數 0–3）" in error


def test_problem_in_a_segment_that_was_not_edited_does_not_block(editor_client, legacy_db):
    """A page may send everything it has loaded back."""
    db, cleanup = legacy_db
    code_a, code_b = _unique_code("TOL-A"), _unique_code("TOL-B")
    _register_cleanup(cleanup, code_a, code_b)
    shape = _unique_code("SHAPE")
    _insert_raw_segment(db, code_a, shape, 5, 5)  # an empty range
    _insert_raw_segment(db, code_b, shape, 6, 9)
    db.commit()
    seg_a, seg_b = _find(editor_client, code_a), _find(editor_client, code_b)
    new_values = [{"process_state": "冷抽中間品", "tol_minus": 0.09, "tol_plus": 0.09}]
    resp = _put(editor_client, _edit_of(seg_a), _edit_of(seg_b, values=new_values))
    assert resp.status_code == 200, resp.text
    assert resp.json()["updated"] == 1


# ---------------------------------------------------------------------------
# Moving several segments at once
# ---------------------------------------------------------------------------


def _three_segments(client, cleanup) -> tuple[str, list[str], list[dict]]:
    """(0, 3], (3, 6], (6, 10] of one group."""
    codes = [_unique_code(f"T{n}") for n in "ABC"]
    _register_cleanup(cleanup, *codes)
    shape = _unique_code("SHAPE")
    resp = _put(
        client,
        _segment_payload(codes[0], shape, 0, 3, 0.01),
        _segment_payload(codes[1], shape, 3, 6, 0.02),
        _segment_payload(codes[2], shape, 6, 10, 0.03),
    )
    assert resp.status_code == 200, resp.text
    return shape, codes, [_find(client, c) for c in codes]


def _layout(client, shape: str) -> list[tuple[str, float, float, float]]:
    rows = [s for s in client.get("/api/param-console/tolerances").json() if s["shape"] == shape]
    return [(s["code"], s["size_gt"], s["size_le"], s["values"][0]["tol_minus"]) for s in rows]


def test_boundaries_can_move_onto_each_others_old_place(editor_client, legacy_db):
    """uk_segment is checked row by row while the batch is written: B's new
    lower bound is C's old one."""
    _, cleanup = legacy_db
    shape, (a, b, c), (seg_a, seg_b, seg_c) = _three_segments(editor_client, cleanup)
    resp = _put(
        editor_client,
        _edit_of(seg_a, size_le=6),
        _edit_of(seg_b, size_gt=6, size_le=10),
        _edit_of(seg_c, size_gt=10, size_le=15),
    )
    assert resp.status_code == 200, resp.text
    assert _layout(editor_client, shape) == [(a, 0, 6, 0.01), (b, 6, 10, 0.02), (c, 10, 15, 0.03)]
    # Stepping aside in between doesn't count as an edit of its own.
    assert _find(editor_client, b)["version"] == seg_b["version"] + 1

    # And back down again, the other direction.
    seg_a, seg_b, seg_c = (_find(editor_client, code) for code in (a, b, c))
    resp = _put(
        editor_client,
        _edit_of(seg_a, size_le=3),
        _edit_of(seg_b, size_gt=3, size_le=6),
        _edit_of(seg_c, size_gt=6, size_le=10),
    )
    assert resp.status_code == 200, resp.text
    assert _layout(editor_client, shape) == [(a, 0, 3, 0.01), (b, 3, 6, 0.02), (c, 6, 10, 0.03)]


def test_codes_can_be_renumbered_in_one_save(editor_client, legacy_db):
    _, cleanup = legacy_db
    shape, (a, b, c), (seg_a, seg_b, seg_c) = _three_segments(editor_client, cleanup)
    last = _unique_code("TD")
    _register_cleanup(cleanup, last)
    resp = _put(
        editor_client, _edit_of(seg_a, code=b), _edit_of(seg_b, code=c), _edit_of(seg_c, code=last)
    )
    assert resp.status_code == 200, resp.text
    assert _layout(editor_client, shape) == [(b, 0, 3, 0.01), (c, 3, 6, 0.02), (last, 6, 10, 0.03)]
    assert _log(editor_client, "tolerance_segments", last)[-1] == ("修改", f"代碼 原值 {c}->{last}")


def test_two_segments_can_swap_places(editor_client, legacy_db):
    _, cleanup = legacy_db
    shape, (a, b, c), (seg_a, seg_b, _) = _three_segments(editor_client, cleanup)
    resp = _put(
        editor_client, _edit_of(seg_a, size_gt=3, size_le=6), _edit_of(seg_b, size_gt=0, size_le=3)
    )
    assert resp.status_code == 200, resp.text
    assert _layout(editor_client, shape) == [(b, 0, 3, 0.02), (a, 3, 6, 0.01), (c, 6, 10, 0.03)]


def test_stale_batch_of_moves_leaves_everything_where_it_was(editor_client, legacy_db):
    _, cleanup = legacy_db
    shape, (a, _b, _c), (seg_a, seg_b, seg_c) = _three_segments(editor_client, cleanup)
    before = _layout(editor_client, shape)
    seg_c["version"] += 5
    resp = _put(
        editor_client, _edit_of(seg_a, size_le=6), _edit_of(seg_b, size_gt=6), _edit_of(seg_c, size_gt=10)
    )
    assert resp.status_code == 409
    assert _layout(editor_client, shape) == before


# ---------------------------------------------------------------------------
# Deleting and merging
# ---------------------------------------------------------------------------


def _save(client, segments: tuple[dict, ...] = (), deleted: tuple[dict, ...] = ()):
    refs = [{"id": s["id"], "version": s["version"], "code": s["code"]} for s in deleted]
    body = {"segments": list(segments), "deleted": refs}
    return client.put("/api/param-console/tolerances", json=body, headers=CSRF_HEADERS)


def test_deleting_a_segment_logs_everything_needed_to_enter_it_again(editor_client, legacy_db):
    db, cleanup = legacy_db
    code = _unique_code("TOL")
    _register_cleanup(cleanup, code)
    shape = _unique_code("SHAPE")
    payload = _segment_payload(code, shape, 3, 6.5, 0.05)
    payload["values"] = [
        {"process_state": "冷抽最終品", "tol_minus": 0.03, "tol_plus": 0},
        {"process_state": "冷抽中間品", "tol_minus": 0, "tol_plus": 0.1},
    ]
    assert _put(editor_client, payload).status_code == 200
    seg = _find(editor_client, code)

    resp = _save(editor_client, deleted=(seg,))
    assert resp.status_code == 200, resp.text
    assert resp.json() == {"inserted": 0, "updated": 0, "deleted": 1}
    assert not _exists(editor_client, code)
    left = db.execute(
        text("SELECT COUNT(*) FROM tolerance_values WHERE segment_id = :id"), {"id": seg["id"]}
    ).scalar_one()
    db.commit()
    assert left == 0

    described = f"{shape}／測試參數 3–6.5；冷抽中間品 0/+0.1、冷抽最終品 -0.03/0"
    assert _log(editor_client, "tolerance_segments", code) == [
        ("新增", f"新增公差段：{described}"),
        ("刪除", f"刪除公差段：{described}"),
    ]


def test_viewer_cannot_delete(viewer_client):
    resp = _save(viewer_client, deleted=({"id": 1, "version": 1, "code": "X"},))
    assert resp.status_code == 403


@pytest.mark.parametrize("keep", ["lower", "upper"])
def test_merging_two_neighbours(editor_client, legacy_db, keep):
    """One of the two grows over the other, which is deleted in the same
    save. When the upper one is kept, it takes over the deleted one's lower
    bound: uk_segment, unless the delete goes first."""
    _, cleanup = legacy_db
    shape, (a, b, c), (seg_a, seg_b, _) = _three_segments(editor_client, cleanup)
    if keep == "lower":
        resp = _save(editor_client, (_edit_of(seg_a, size_le=6),), (seg_b,))
        expected = [(a, 0, 6, 0.01), (c, 6, 10, 0.03)]
    else:
        # ...and the deleted one's code as well.
        resp = _save(editor_client, (_edit_of(seg_b, size_gt=0, code=a),), (seg_a,))
        expected = [(a, 0, 6, 0.02), (c, 6, 10, 0.03)]
    assert resp.status_code == 200, resp.text
    assert resp.json() == {"inserted": 0, "updated": 1, "deleted": 1}
    assert _layout(editor_client, shape) == expected


def test_deleted_code_and_range_can_be_reused_in_the_same_save(editor_client, legacy_db):
    _, cleanup = legacy_db
    shape, (a, b, c), (_, seg_b, _) = _three_segments(editor_client, cleanup)
    resp = _save(editor_client, (_segment_payload(b, shape, 3, 6, 0.5),), (seg_b,))
    assert resp.status_code == 200, resp.text
    assert resp.json() == {"inserted": 1, "updated": 0, "deleted": 1}
    assert _layout(editor_client, shape) == [(a, 0, 3, 0.01), (b, 3, 6, 0.5), (c, 6, 10, 0.03)]


def test_stale_delete_is_refused_together_with_the_rest_of_the_batch(editor_client, legacy_db):
    _, cleanup = legacy_db
    shape, (a, b, c), (seg_a, seg_b, _) = _three_segments(editor_client, cleanup)
    values = [{"process_state": "冷抽中間品", "tol_minus": 0.9, "tol_plus": 0.9}]
    assert _put(editor_client, _edit_of(seg_b, values=values)).status_code == 200  # someone else

    resp = _save(editor_client, (_edit_of(seg_a, size_le=6),), (seg_b,))
    assert resp.status_code == 409
    assert resp.json()["detail"]["conflicts"] == [b]
    assert _layout(editor_client, shape) == [(a, 0, 3, 0.01), (b, 3, 6, 0.9), (c, 6, 10, 0.03)]


def test_deleting_or_editing_what_is_already_gone_is_a_conflict(editor_client, legacy_db):
    _, cleanup = legacy_db
    _, (_a, b, _c), (_, seg_b, _) = _three_segments(editor_client, cleanup)
    assert _save(editor_client, deleted=(seg_b,)).status_code == 200
    for resp in (_save(editor_client, deleted=(seg_b,)), _put(editor_client, _edit_of(seg_b, size_le=5))):
        assert resp.status_code == 409
        assert resp.json()["detail"]["conflicts"] == [f"{b}（已經被刪除）"]


def test_editing_and_deleting_the_same_segment_in_one_save_is_refused(editor_client, legacy_db):
    _, cleanup = legacy_db
    _, (a, *_), (seg_a, *_) = _three_segments(editor_client, cleanup)
    resp = _save(editor_client, (_edit_of(seg_a, size_le=2),), (seg_a,))
    assert resp.status_code == 422
    assert _exists(editor_client, a)


def test_one_deletes_while_the_other_edits(legacy_db, editor_client):
    """Released at the same instant, exactly one of the two may succeed, and
    the table must show that one's result."""
    _, cleanup = legacy_db
    for _ in range(5):
        _, (a, *_), (seg_a, *_) = _three_segments(editor_client, cleanup)
        barrier = threading.Barrier(2)
        outcomes: dict[str, str] = {}

        def attempt(name: str, segments, deleted, barrier=barrier, outcomes=outcomes) -> None:
            with SessionLocal() as db:
                barrier.wait(timeout=5)
                try:
                    save_tolerances(db, segments, deleted, acting_user=name)
                    outcomes[name] = "saved"
                except SaveConflictError:
                    outcomes[name] = "conflict"
                except Exception as exc:  # surfaced by the assertions below
                    outcomes[name] = f"unexpected: {exc!r}"

        edit = ToleranceSegmentSaveItem(**_edit_of(seg_a, size_le=2))
        ref = ToleranceSegmentDelete(id=seg_a["id"], version=seg_a["version"])
        threads = [
            threading.Thread(target=attempt, args=("edit", [edit], [])),
            threading.Thread(target=attempt, args=("delete", [], [ref])),
        ]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=20)
        assert sorted(outcomes.values()) == ["conflict", "saved"], outcomes
        assert _exists(editor_client, a) == (outcomes["edit"] == "saved")
