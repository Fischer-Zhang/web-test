from __future__ import annotations

from uuid import uuid4

import pytest
from sqlalchemy import text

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
            "heat_treat_hardness_min": 60,
            "heat_treat_hardness_max": 75,
            "heat_treat_hardness_unit": "HRB",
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
    # The element rows are logged under "鋼種|元素".
    cleanup.append(
        ("DELETE FROM change_log WHERE record_key = :n OR record_key LIKE CONCAT(:n, '|%')", {"n": name})
    )


def test_list_requires_login(client):
    resp = client.get("/api/param-console/steel-grades")
    assert resp.status_code == 401


def test_the_list_has_both_hardnesses_of_every_grade(viewer_client):
    resp = viewer_client.get("/api/param-console/steel-grades")
    assert resp.status_code == 200
    hardness = {grade["name"]: grade["annealing"] for grade in resp.json()}
    assert hardness["TEST-1008"] == {
        "heat_treat_hardness_min": 60.0,
        "heat_treat_hardness_max": 75.0,
        "heat_treat_hardness_unit": "HRB",
        "forming_hardness_min": 80.0,
        "forming_hardness_max": 90.0,
        "forming_hardness_unit": "HRB",
    }
    # This one has no conditions at all.
    assert hardness["TEST-SCM415"] is None


def test_viewer_cannot_create(viewer_client):
    resp = viewer_client.post(
        "/api/param-console/steel-grades", json=_base_payload(_unique_name()), headers=CSRF_HEADERS
    )
    assert resp.status_code == 403


def test_get_unknown_id_404s(viewer_client):
    resp = viewer_client.get("/api/param-console/steel-grades/999999999")
    assert resp.status_code == 404


def test_create_requires_at_least_one_element(editor_client):
    payload = _base_payload(_unique_name())
    payload["compositions"] = []
    resp = editor_client.post("/api/param-console/steel-grades", json=payload, headers=CSRF_HEADERS)
    assert resp.status_code == 422
    assert any("化學成分" in e for e in resp.json()["detail"]["errors"])


def test_create_rejects_cool_to_temp_above_hold_temp(editor_client):
    payload = _base_payload(_unique_name())
    payload["annealing"]["cool_to_temp"] = 999
    resp = editor_client.post("/api/param-console/steel-grades", json=payload, headers=CSRF_HEADERS)
    assert resp.status_code == 422
    assert any("爐冷至溫度" in e for e in resp.json()["detail"]["errors"])


@pytest.mark.parametrize(
    ("kind", "low", "high", "unit", "expected"),
    [
        ("heat_treat", 90, 60, "HRB", ["熱處理硬度下限 不可大於 熱處理硬度上限"]),
        ("forming", 22, 12, "HRC", ["成型加工硬度下限 不可大於 成型加工硬度上限"]),
        # A number without its unit could be either scale.
        ("forming", 12, 22, None, ["成型加工硬度單位 請選 HRB 或 HRC"]),
        ("heat_treat", None, 75, " ", ["熱處理硬度單位 請選 HRB 或 HRC"]),
        ("heat_treat", None, None, "HV", ["熱處理硬度單位 請選 HRB 或 HRC"]),
        # Measured in HRB, but the unit was left at HRC.
        (
            "forming",
            88,
            98,
            "HRC",
            ["成型加工硬度下限（HRC） 必須介於 0–80", "成型加工硬度上限（HRC） 必須介於 0–80"],
        ),
    ],
)
def test_create_rejects_a_hardness_that_cannot_be_right(editor_client, kind, low, high, unit, expected):
    payload = _base_payload(_unique_name())
    values = {"min": low, "max": high, "unit": unit}
    payload["annealing"].update({f"{kind}_hardness_{part}": value for part, value in values.items()})
    resp = editor_client.post("/api/param-console/steel-grades", json=payload, headers=CSRF_HEADERS)
    assert resp.status_code == 422, resp.text
    assert resp.json()["detail"]["errors"] == [f"‧標準退火條件：{e}" for e in expected]


def test_create_rejects_duplicate_element(editor_client):
    payload = _base_payload(_unique_name())
    payload["compositions"].append({"element": "C", "min_pct": 0.1, "max_pct": 0.2})
    resp = editor_client.post("/api/param-console/steel-grades", json=payload, headers=CSRF_HEADERS)
    assert resp.status_code == 422
    assert any("重複" in e for e in resp.json()["detail"]["errors"])


def test_create_list_update_and_conflict_round_trip(editor_client, legacy_db):
    _, cleanup = legacy_db
    name = _unique_name()
    _register_cleanup(cleanup, name)

    create_resp = editor_client.post(
        "/api/param-console/steel-grades", json=_base_payload(name), headers=CSRF_HEADERS
    )
    assert create_resp.status_code == 201
    grade_id = create_resp.json()["id"]
    assert create_resp.json()["version"] == 1

    list_resp = editor_client.get("/api/param-console/steel-grades", params={"keyword": name})
    assert any(item["name"] == name for item in list_resp.json())

    get_resp = editor_client.get(f"/api/param-console/steel-grades/{grade_id}")
    detail = get_resp.json()
    assert detail["compositions"] == [
        {"element": "C", "min_pct": 0.06, "max_pct": 0.08, "raw_text": "0.06-0.08"}
    ]
    # STORED GENERATED columns, computed by the database itself (db/business-rules.md §6).
    assert detail["annealing"]["heat_hours"] == 1.7
    assert detail["annealing"]["cool_hours"] == 12.0
    assert detail["annealing"]["heat_treat_hardness_center"] == 68.0

    # Update with the correct version: succeeds, version bumps.
    update_payload = _base_payload(name)
    update_payload["version"] = 1
    update_payload["remarks"] = "備註測試"
    update_resp = editor_client.put(
        f"/api/param-console/steel-grades/{grade_id}", json=update_payload, headers=CSRF_HEADERS
    )
    assert update_resp.status_code == 200
    assert update_resp.json()["version"] == 2

    # Replaying the now-stale version must conflict, not silently overwrite.
    conflict_resp = editor_client.put(
        f"/api/param-console/steel-grades/{grade_id}", json=update_payload, headers=CSRF_HEADERS
    )
    assert conflict_resp.status_code == 409
    assert conflict_resp.json()["detail"]["reason"] == "stale"
    assert conflict_resp.json()["detail"]["conflicts"] == [name]

    log_resp = editor_client.get("/api/param-console/change-log", params={"table_name": "steel_grades"})
    notes = [item["change_note"] for item in log_resp.json()["items"] if item["record_key"] == name]
    assert any("新增鋼種" in n for n in notes)
    assert any("備註" in n and "備註測試" in n for n in notes)


def test_search_looks_at_every_name_a_grade_goes_by(editor_client, legacy_db):
    _, cleanup = legacy_db
    mark = uuid4().hex[:8]
    first, second = f"TEST-SG-{mark}-A", f"TEST-SG-{mark}-B"
    for name, extra in (
        (first, {"short_name": f"短{mark}", "code": f"9{mark[:3]}"}),
        (second, {"subcategory": f"子{mark}", "remarks": "只寫在備註的字"}),
    ):
        _register_cleanup(cleanup, name)
        payload = {**_base_payload(name), **extra}
        resp = editor_client.post("/api/param-console/steel-grades", json=payload, headers=CSRF_HEADERS)
        assert resp.status_code == 201, resp.json()

    def found(keyword: str) -> list[str]:
        resp = editor_client.get("/api/param-console/steel-grades", params={"keyword": keyword})
        return [item["name"] for item in resp.json() if mark in item["name"]]

    assert found(mark) == [first, second]
    assert found(f"短{mark}") == [first]
    assert found(f"9{mark[:3]} {mark}") == [first]
    assert found(f"子{mark}") == [second]
    # Every word has to be found, each in whichever column has it.
    assert found(f"  測試標準   {mark}-B ") == [second]
    assert found(f"{mark}-A {mark}-B") == []
    # % and _ are ordinary characters, not wildcards.
    assert found(f"{mark}%") == []
    assert found(f"{mark}_A") == []


def test_update_with_no_actual_changes_is_a_noop(editor_client, legacy_db):
    _, cleanup = legacy_db
    name = _unique_name()
    _register_cleanup(cleanup, name)

    create_resp = editor_client.post(
        "/api/param-console/steel-grades", json=_base_payload(name), headers=CSRF_HEADERS
    )
    grade_id = create_resp.json()["id"]

    same_payload = _base_payload(name)
    same_payload["version"] = 1
    resp = editor_client.put(
        f"/api/param-console/steel-grades/{grade_id}", json=same_payload, headers=CSRF_HEADERS
    )
    assert resp.status_code == 200
    assert resp.json()["version"] == 1  # unchanged -- nothing was actually different

    log_resp = editor_client.get("/api/param-console/change-log", params={"table_name": "steel_grades"})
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
    services/steel_grades.py's attributes.flag_modified() call.
    """
    _, cleanup = legacy_db
    name = _unique_name()
    _register_cleanup(cleanup, name)

    create_resp = editor_client.post(
        "/api/param-console/steel-grades", json=_base_payload(name), headers=CSRF_HEADERS
    )
    grade_id = create_resp.json()["id"]

    comp_only_payload = _base_payload(name)
    comp_only_payload["version"] = 1
    comp_only_payload["compositions"][0]["max_pct"] = 0.5
    comp_only_payload["compositions"][0]["raw_text"] = "0.06-0.5"
    resp = editor_client.put(
        f"/api/param-console/steel-grades/{grade_id}", json=comp_only_payload, headers=CSRF_HEADERS
    )
    assert resp.status_code == 200
    assert resp.json()["version"] == 2  # must have bumped, not silently stayed at 1

    detail = editor_client.get(f"/api/param-console/steel-grades/{grade_id}").json()
    assert detail["compositions"][0]["max_pct"] == 0.5

    # Replaying the now-stale version (1) must conflict, proving the lock
    # genuinely covers composition-only edits too.
    conflict_resp = editor_client.put(
        f"/api/param-console/steel-grades/{grade_id}", json=comp_only_payload, headers=CSRF_HEADERS
    )
    assert conflict_resp.status_code == 409


def test_duplicate_name_on_create_is_a_clean_conflict(editor_client, legacy_db):
    _, cleanup = legacy_db
    name = _unique_name()
    _register_cleanup(cleanup, name)

    first = editor_client.post(
        "/api/param-console/steel-grades", json=_base_payload(name), headers=CSRF_HEADERS
    )
    assert first.status_code == 201

    dup = editor_client.post(
        "/api/param-console/steel-grades", json=_base_payload(name), headers=CSRF_HEADERS
    )
    assert dup.status_code == 409
    assert name in dup.json()["detail"]["message"]


# ---------------------------------------------------------------------------
# Every problem is named, and none of them reaches the database
# ---------------------------------------------------------------------------


def _post(client, payload: dict):
    return client.post("/api/param-console/steel-grades", json=payload, headers=CSRF_HEADERS)


def _put(client, grade_id: int, payload: dict):
    return client.put(f"/api/param-console/steel-grades/{grade_id}", json=payload, headers=CSRF_HEADERS)


def _get(client, grade_id: int) -> dict:
    resp = client.get(f"/api/param-console/steel-grades/{grade_id}")
    assert resp.status_code == 200, resp.text
    return resp.json()


def _edit_of(detail: dict, **changes) -> dict:
    """What the page sends back after loading `detail` and changing a few
    fields: the generated annealing values stay behind."""
    keys = (
        "code standard category subcategory name short_name other_elements "
        "characteristics remarks status version compositions annealing"
    ).split()
    payload = {k: detail[k] for k in keys}
    if payload["annealing"]:
        generated = ("heat_hours", "cool_hours", "heat_treat_hardness_center")
        payload["annealing"] = {k: v for k, v in payload["annealing"].items() if k not in generated}
    return {**payload, **changes}


def _log(client, table: str, record_key: str) -> list[tuple[str, str]]:
    """(action, note) pairs, oldest first."""
    params = {"table_name": table, "page_size": 200}
    items = client.get("/api/param-console/change-log", params=params).json()["items"]
    return [(i["action_type"], i["change_note"]) for i in reversed(items) if i["record_key"] == record_key]


@pytest.mark.parametrize(
    ("field", "value", "expected"),
    [
        ("hold_temp", None, "保溫溫度 不可空白"),
        ("heat_rate", None, "升溫速率 不可空白"),
        ("heat_rate", 0, "升溫速率 必須介於 1–2000"),
        ("hold_temp", 720.5, "保溫溫度 必須是整數"),
        ("hold_temp", 99999, "保溫溫度 必須介於 0–2000"),  # past SMALLINT: used to be a 500
        ("hold_hours", 6.25, "保溫時數 最多只能有 1 位小數"),
        ("heat_treat_hardness_max", 1000, "熱處理硬度上限（HRB） 必須介於 0–130"),
        ("anneal_type", "長" * 65, "退火型式 不可超過 64 個字"),
    ],
)
def test_annealing_problems_name_the_field(editor_client, field, value, expected):
    payload = _base_payload(_unique_name())
    payload["annealing"][field] = value
    resp = _post(editor_client, payload)
    assert resp.status_code == 422, resp.text
    detail = resp.json()["detail"]
    assert detail["errors"] == [f"‧標準退火條件：{expected}"]
    assert detail["issues"][0]["columns"] == [f"annealing.{field}"]


@pytest.mark.parametrize(
    ("field", "limit"),
    [
        ("code", 10),
        ("standard", 32),
        ("category", 32),
        ("subcategory", 32),
        ("name", 64),
        ("short_name", 32),
        ("other_elements", 100),
        ("characteristics", 255),
        ("remarks", 500),
    ],
)
def test_text_longer_than_its_column_is_named(editor_client, field, limit):
    payload = _base_payload(_unique_name())
    payload[field] = "長" * (limit + 1)
    resp = _post(editor_client, payload)
    assert resp.status_code == 422, resp.text
    (error,) = resp.json()["detail"]["errors"]
    assert f"不可超過 {limit} 個字（目前 {limit + 1} 個）" in error
    assert resp.json()["detail"]["issues"][0]["columns"] == [field]


@pytest.mark.parametrize(
    ("composition", "expected"),
    [
        ({"element": "C"}, "「C」含量下限、上限 至少要填一個"),
        ({"element": "C", "raw_text": "少許"}, "「C」含量下限、上限 至少要填一個"),
        ({"element": "", "min_pct": 0.1}, "第 1 列填了含量，但沒有選元素"),
        ({"element": "Zz", "min_pct": 0.1}, "「Zz」不在元素清單裡"),
        ({"element": "Cxyz", "min_pct": 0.1}, "「Cxyz」不在元素清單裡"),  # VARCHAR(2)
        ({"element": "C", "min_pct": 0.12345}, "「C」含量下限 最多只能有 4 位小數"),
        ({"element": "C", "max_pct": 101}, "「C」含量上限 必須介於 0–100"),
        ({"element": "C", "min_pct": 0.5, "max_pct": 0.1}, "「C」含量下限 不可大於 含量上限"),
    ],
)
def test_composition_problems_name_the_element(editor_client, composition, expected):
    payload = _base_payload(_unique_name())
    payload["compositions"] = [composition]
    resp = _post(editor_client, payload)
    assert resp.status_code == 422, resp.text
    assert resp.json()["detail"]["errors"] == [f"‧化學成分：{expected}"]


def test_every_problem_is_reported_at_once(editor_client):
    payload = _base_payload("")
    payload["standard"] = " "
    payload["annealing"].update(hold_temp=None, cool_rate=None)
    resp = _post(editor_client, payload)
    assert resp.status_code == 422
    assert resp.json()["detail"]["errors"] == [
        "‧國籍規格 不可空白",
        "‧鋼種名稱 不可空白",
        "‧標準退火條件：保溫溫度 不可空白",
        "‧標準退火條件：爐冷速率 不可空白",
    ]


# ---------------------------------------------------------------------------
# Saving
# ---------------------------------------------------------------------------


def test_every_change_is_logged_where_excel_logs_it(editor_client, legacy_db):
    _, cleanup = legacy_db
    name = _unique_name()
    _register_cleanup(cleanup, name)
    payload = _base_payload(name)
    payload["compositions"].append({"element": "Mn", "max_pct": 0.5, "raw_text": "≤0.5"})
    grade_id = _post(editor_client, payload).json()["id"]

    detail = _get(editor_client, grade_id)
    edit = _edit_of(detail, short_name="簡", status="停用")
    edit["compositions"] = [
        {"element": "C", "min_pct": 0.05, "max_pct": 0.08, "raw_text": "0.05-0.08"},
        {"element": "Si", "min_pct": 0.1, "max_pct": None, "raw_text": "≥0.1"},
    ]
    edit["annealing"].update(hold_temp=730, heat_treat_hardness_max=None, hold_hours=6)
    edit["annealing"].update(forming_hardness_min=12, forming_hardness_max=22, forming_hardness_unit="HRC")
    assert _put(editor_client, grade_id, edit).status_code == 200

    assert _log(editor_client, "steel_grades", name) == [
        ("新增", "新增鋼種"),
        ("停用", "使用狀態 原值 使用中->停用"),
        ("修改", "簡稱 原值 (空)->簡"),
    ]
    assert _log(editor_client, "steel_compositions", f"{name}|C") == [
        ("修改", "成分 C 原值 0.06-0.08->0.05-0.08")
    ]
    assert _log(editor_client, "steel_compositions", f"{name}|Mn") == [("修改", "成分 Mn 原值 ≤0.5->(空)")]
    assert _log(editor_client, "steel_compositions", f"{name}|Si") == [("修改", "成分 Si 原值 (空)->≥0.1")]
    assert _log(editor_client, "steel_annealing", name) == [
        ("修改", "保溫溫度 原值 720->730"),
        ("修改", "保溫時數 原值 (空)->6"),
        ("修改", "熱處理硬度上限 原值 75->(空)"),
        ("修改", "成型加工硬度下限 原值 (空)->12"),
        ("修改", "成型加工硬度上限 原值 (空)->22"),
        ("修改", "成型加工硬度單位 原值 (空)->HRC"),
    ]
    stored = _get(editor_client, grade_id)["annealing"]
    assert [stored[f"heat_treat_hardness_{part}"] for part in ("min", "max", "unit")] == [60, None, "HRB"]
    assert [stored[f"forming_hardness_{part}"] for part in ("min", "max", "unit")] == [12, 22, "HRC"]


def test_removed_annealing_can_be_restored_from_the_log(editor_client, legacy_db):
    _, cleanup = legacy_db
    name = _unique_name()
    _register_cleanup(cleanup, name)
    annealing = {
        **_base_payload(name)["annealing"],
        "forming_hardness_min": 12,
        "forming_hardness_max": 22,
        "forming_hardness_unit": "HRC",
    }
    payload = {**_base_payload(name), "annealing": annealing}
    grade_id = _post(editor_client, payload).json()["id"]

    detail = _get(editor_client, grade_id)
    assert _put(editor_client, grade_id, _edit_of(detail, annealing=None)).status_code == 200
    detail = _get(editor_client, grade_id)
    assert detail["annealing"] is None
    values = (
        "保溫溫度 720、升溫速率 100、爐冷速率 10、爐冷至溫度 600、"
        "熱處理硬度下限 60、熱處理硬度上限 75、熱處理硬度單位 HRB、"
        "成型加工硬度下限 12、成型加工硬度上限 22、成型加工硬度單位 HRC"
    )
    assert _log(editor_client, "steel_annealing", name) == [("刪除", f"刪除標準退火條件：{values}")]

    again = _edit_of(detail, annealing=annealing)
    assert _put(editor_client, grade_id, again).status_code == 200
    assert _get(editor_client, grade_id)["annealing"]["cool_hours"] == 12.0
    assert _log(editor_client, "steel_annealing", name)[-1] == ("新增", f"新增標準退火條件：{values}")


def test_numbers_that_disagree_with_their_text_can_be_corrected(editor_client, legacy_db):
    """The text already says ≤0.03, only the stored number is wrong. Comparing
    the text alone called the correction "no change" and dropped it."""
    db, cleanup = legacy_db
    name = _unique_name()
    _register_cleanup(cleanup, name)
    payload = _base_payload(name)
    payload["compositions"] = [{"element": "P", "max_pct": 0.3, "raw_text": "≤0.03"}]
    grade_id = _post(editor_client, payload).json()["id"]

    detail = _get(editor_client, grade_id)
    edit = _edit_of(detail)
    edit["compositions"] = [{"element": "P", "min_pct": None, "max_pct": 0.03, "raw_text": "≤0.03"}]
    assert _put(editor_client, grade_id, edit).status_code == 200
    assert _get(editor_client, grade_id)["compositions"][0]["max_pct"] == 0.03
    assert _log(editor_client, "steel_compositions", f"{name}|P") == [("修改", "成分 P 原值 ≤0.3->≤0.03")]


def test_data_from_excel_that_this_page_would_not_accept_does_not_block_other_edits(
    editor_client, legacy_db
):
    """An element without numbers, one that isn't in the list, and text with a
    stray space: untouched, they stay exactly as they are."""
    db, cleanup = legacy_db
    name = _unique_name()
    _register_cleanup(cleanup, name)
    grade_id = _post(editor_client, _base_payload(name)).json()["id"]
    db.execute(
        text(
            "INSERT INTO steel_compositions (grade_id, element, raw_text) VALUES"
            " (:id, 'Mo', '少許'), (:id, 'Zr', '≤0.1')"
        ),
        {"id": grade_id},
    )
    db.execute(text("UPDATE steel_grades SET characteristics = '特性 ' WHERE id = :id"), {"id": grade_id})
    db.commit()

    detail = _get(editor_client, grade_id)
    resp = _put(editor_client, grade_id, _edit_of(detail, remarks="  只改備註  "))
    assert resp.status_code == 200, resp.text
    after = _get(editor_client, grade_id)
    assert after["remarks"] == "只改備註"
    assert after["characteristics"] == "特性 "
    assert after["compositions"] == detail["compositions"]
    assert _log(editor_client, "steel_grades", name)[1:] == [("修改", "備註 原值 (空)->只改備註")]


def test_renaming_onto_a_taken_name_says_which_and_whether_it_is_inactive(editor_client, legacy_db):
    _, cleanup = legacy_db
    taken, name = _unique_name(), _unique_name()
    _register_cleanup(cleanup, taken)
    _register_cleanup(cleanup, name)
    payload = _base_payload(taken)
    payload["status"] = "停用"
    assert _post(editor_client, payload).status_code == 201
    grade_id = _post(editor_client, _base_payload(name)).json()["id"]

    resp = _put(editor_client, grade_id, _edit_of(_get(editor_client, grade_id), name=taken))
    assert resp.status_code == 409
    detail = resp.json()["detail"]
    assert detail["reason"] == "duplicate"
    assert taken in detail["message"] and "停用" in detail["message"]
    assert detail["issues"][0]["columns"] == ["name"]
    assert _get(editor_client, grade_id)["name"] == name


def test_a_long_display_name_can_save(client, db_session, legacy_db):
    """created_by/updated_by are VARCHAR(32), display_name VARCHAR(50)."""
    from app.models.app_user import UserRole
    from tests.conftest import _login_as

    _, cleanup = legacy_db
    name = _unique_name()
    _register_cleanup(cleanup, name)
    editor = _login_as(client, db_session, UserRole.editor, "長" * 40)
    resp = _post(editor, _base_payload(name))
    assert resp.status_code == 201, resp.text
    detail = _get(editor, resp.json()["id"])
    assert detail["updated_by"] == detail["created_by"] == "長" * 32
