from __future__ import annotations

from uuid import uuid4

CSRF_HEADERS = {"X-Requested-With": "web"}


def _unique_name() -> str:
    return f"TEST-SG-{uuid4().hex[:8]}"


def _base_payload(name: str) -> dict:
    return {
        "standard": "測試標準",
        "category": "測試類別",
        "name": name,
        "status": "使用中",
        "compositions": [{"element": "C", "min_pct": 0.06, "max_pct": 0.08, "raw_text": "0.06-0.08"}],
        "annealing": {
            "hold_temp": 720,
            "heat_rate": 100,
            "cool_rate": 10,
            "cool_to_temp": 600,
            "hrb_min": 60,
            "hrb_max": 75,
        },
    }


def _register_cleanup(cleanup: list, name: str) -> None:
    # legacy_db runs these in REVERSE of append order, so append in the same
    # order the rows were actually created in (steel_grades, then its
    # children) -- reversal then deletes children before the steel_grades
    # parent they have a foreign key on. (Appending child-first here would
    # run the parent's DELETE first and hit a real FK violation -- this bit
    # test_grids.py once too, see db/business-rules.md's test history.)
    cleanup.append(("DELETE FROM steel_grades WHERE name = :n", {"n": name}))
    cleanup.append(
        (
            "DELETE FROM steel_compositions WHERE grade_id IN (SELECT id FROM steel_grades WHERE name = :n)",
            {"n": name},
        )
    )
    cleanup.append(
        (
            "DELETE FROM steel_annealing WHERE grade_id IN (SELECT id FROM steel_grades WHERE name = :n)",
            {"n": name},
        )
    )
    cleanup.append(("DELETE FROM change_log WHERE record_key = :n", {"n": name}))


def test_list_requires_login(client):
    resp = client.get("/api/steel-grades")
    assert resp.status_code == 401


def test_viewer_cannot_create(viewer_client):
    resp = viewer_client.post("/api/steel-grades", json=_base_payload(_unique_name()), headers=CSRF_HEADERS)
    assert resp.status_code == 403


def test_get_unknown_id_404s(viewer_client):
    resp = viewer_client.get("/api/steel-grades/999999999")
    assert resp.status_code == 404


def test_create_requires_at_least_one_element(editor_client):
    payload = _base_payload(_unique_name())
    payload["compositions"] = []
    resp = editor_client.post("/api/steel-grades", json=payload, headers=CSRF_HEADERS)
    assert resp.status_code == 422
    assert any("化學成分" in e for e in resp.json()["detail"]["errors"])


def test_create_rejects_cool_to_temp_above_hold_temp(editor_client):
    payload = _base_payload(_unique_name())
    payload["annealing"]["cool_to_temp"] = 999
    resp = editor_client.post("/api/steel-grades", json=payload, headers=CSRF_HEADERS)
    assert resp.status_code == 422
    assert any("爐冷至溫度" in e for e in resp.json()["detail"]["errors"])


def test_create_rejects_hrb_min_above_max(editor_client):
    payload = _base_payload(_unique_name())
    payload["annealing"]["hrb_min"] = 90
    payload["annealing"]["hrb_max"] = 60
    resp = editor_client.post("/api/steel-grades", json=payload, headers=CSRF_HEADERS)
    assert resp.status_code == 422
    assert any("HRB" in e for e in resp.json()["detail"]["errors"])


def test_create_rejects_duplicate_element(editor_client):
    payload = _base_payload(_unique_name())
    payload["compositions"].append({"element": "C", "min_pct": 0.1, "max_pct": 0.2})
    resp = editor_client.post("/api/steel-grades", json=payload, headers=CSRF_HEADERS)
    assert resp.status_code == 422
    assert any("重複" in e for e in resp.json()["detail"]["errors"])


def test_create_list_update_and_conflict_round_trip(editor_client, legacy_db):
    _, cleanup = legacy_db
    name = _unique_name()
    _register_cleanup(cleanup, name)

    create_resp = editor_client.post("/api/steel-grades", json=_base_payload(name), headers=CSRF_HEADERS)
    assert create_resp.status_code == 201
    grade_id = create_resp.json()["id"]
    assert create_resp.json()["version"] == 1

    list_resp = editor_client.get("/api/steel-grades", params={"keyword": name})
    assert any(item["name"] == name for item in list_resp.json())

    get_resp = editor_client.get(f"/api/steel-grades/{grade_id}")
    detail = get_resp.json()
    assert detail["compositions"] == [
        {"element": "C", "min_pct": 0.06, "max_pct": 0.08, "raw_text": "0.06-0.08"}
    ]
    # STORED GENERATED columns, computed by the database itself (db/business-rules.md §6).
    assert detail["annealing"]["heat_hours"] == 1.7
    assert detail["annealing"]["cool_hours"] == 12.0
    assert detail["annealing"]["hrb_center"] == 68.0

    # Update with the correct version: succeeds, version bumps.
    update_payload = _base_payload(name)
    update_payload["version"] = 1
    update_payload["remarks"] = "備註測試"
    update_resp = editor_client.put(
        f"/api/steel-grades/{grade_id}", json=update_payload, headers=CSRF_HEADERS
    )
    assert update_resp.status_code == 200
    assert update_resp.json()["version"] == 2

    # Replaying the now-stale version must conflict, not silently overwrite.
    conflict_resp = editor_client.put(
        f"/api/steel-grades/{grade_id}", json=update_payload, headers=CSRF_HEADERS
    )
    assert conflict_resp.status_code == 409

    log_resp = editor_client.get("/api/change-log", params={"table_name": "steel_grades"})
    notes = [item["change_note"] for item in log_resp.json()["items"] if item["record_key"] == name]
    assert any("新增鋼種" in n for n in notes)
    assert any("備註" in n and "備註測試" in n for n in notes)


def test_update_with_no_actual_changes_is_a_noop(editor_client, legacy_db):
    _, cleanup = legacy_db
    name = _unique_name()
    _register_cleanup(cleanup, name)

    create_resp = editor_client.post("/api/steel-grades", json=_base_payload(name), headers=CSRF_HEADERS)
    grade_id = create_resp.json()["id"]

    same_payload = _base_payload(name)
    same_payload["version"] = 1
    resp = editor_client.put(f"/api/steel-grades/{grade_id}", json=same_payload, headers=CSRF_HEADERS)
    assert resp.status_code == 200
    assert resp.json()["version"] == 1  # unchanged -- nothing was actually different

    log_resp = editor_client.get("/api/change-log", params={"table_name": "steel_grades"})
    notes = [item["change_note"] for item in log_resp.json()["items"] if item["record_key"] == name]
    assert notes == ["新增鋼種"]  # no extra "修改" entry for a no-op save


def test_composition_only_change_still_bumps_version(editor_client, legacy_db):
    """Regression test: a save that changes ONLY the nested composition (no
    basic field, no status, no annealing change) must still bump
    steel_grades.version, since the lock is meant to cover the whole
    aggregate (db/business-rules.md §12). This specifically exercises the
    case where `grade.updated_by = acting_user` is a no-op (editor_client
    always logs in as the same fixed display name, matching what
    create_steel_grade already stamped) -- SQLAlchemy's history tracking
    optimises away a same-value assignment, which previously meant NOTHING
    on steel_grades' own row was flushed and the version silently stayed
    at 1 even though steel_compositions genuinely changed. Caught and fixed
    while building the equivalent tolerances.py batch save; see
    app/services/steel_grades.py's attributes.flag_modified() call.
    """
    _, cleanup = legacy_db
    name = _unique_name()
    _register_cleanup(cleanup, name)

    create_resp = editor_client.post("/api/steel-grades", json=_base_payload(name), headers=CSRF_HEADERS)
    grade_id = create_resp.json()["id"]

    comp_only_payload = _base_payload(name)
    comp_only_payload["version"] = 1
    comp_only_payload["compositions"][0]["max_pct"] = 0.5
    comp_only_payload["compositions"][0]["raw_text"] = "0.06-0.5"
    resp = editor_client.put(f"/api/steel-grades/{grade_id}", json=comp_only_payload, headers=CSRF_HEADERS)
    assert resp.status_code == 200
    assert resp.json()["version"] == 2  # must have bumped, not silently stayed at 1

    detail = editor_client.get(f"/api/steel-grades/{grade_id}").json()
    assert detail["compositions"][0]["max_pct"] == 0.5

    # Replaying the now-stale version (1) must conflict, proving the lock
    # genuinely covers composition-only edits too.
    conflict_resp = editor_client.put(
        f"/api/steel-grades/{grade_id}", json=comp_only_payload, headers=CSRF_HEADERS
    )
    assert conflict_resp.status_code == 409


def test_duplicate_name_on_create_is_a_clean_conflict(editor_client, legacy_db):
    _, cleanup = legacy_db
    name = _unique_name()
    _register_cleanup(cleanup, name)

    first = editor_client.post("/api/steel-grades", json=_base_payload(name), headers=CSRF_HEADERS)
    assert first.status_code == 201

    dup = editor_client.post("/api/steel-grades", json=_base_payload(name), headers=CSRF_HEADERS)
    assert dup.status_code == 409
    assert name in dup.json()["detail"]["message"]
