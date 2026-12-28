from __future__ import annotations


def test_requires_login(client):
    resp = client.get("/api/param-console/furnace-groups")
    assert resp.status_code == 401


def test_default_tolerance_groups_dev_seed_into_three(viewer_client):
    """Matches the hand-worked-out expectation against the known dev_seed
    rows: TEST-1008 (720°C, 6h), TEST-1010 (727°C, 8h), and the one custom
    preset (700°C, 8h). With the default tolerances (0h / 20°C) the two
    8h items don't merge because their temps are 27°C apart (> 20)."""
    resp = viewer_client.get("/api/param-console/furnace-groups")
    assert resp.status_code == 200
    body = resp.json()
    assert body["hour_tolerance"] == 0
    assert body["temp_tolerance"] == 20
    labels_by_group = [[i["label"] for i in g["items"]] for g in body["groups"]]
    assert ["測試客戶-測試產品-T1-S55C（第1次退）"] in labels_by_group
    assert ["TEST-1008"] in labels_by_group
    assert ["TEST-1010"] in labels_by_group
    # Sorted by (temp_min, hours_min): custom(700) < TEST-1008(720) < TEST-1010(727)
    assert [g["temp_min"] for g in body["groups"]] == sorted(g["temp_min"] for g in body["groups"])


def test_wider_tolerance_merges_into_fewer_groups(viewer_client):
    resp = viewer_client.get(
        "/api/param-console/furnace-groups", params={"hour_tolerance": 5, "temp_tolerance": 30}
    )
    assert resp.status_code == 200
    groups = resp.json()["groups"]
    assert len(groups) == 1
    assert groups[0]["count"] >= 3


def test_max_groups_exceeded_errors_instead_of_truncating(viewer_client):
    resp = viewer_client.get("/api/param-console/furnace-groups", params={"max_groups": 1})
    assert resp.status_code == 422
    assert "超過上限" in resp.json()["detail"]


def test_negative_tolerance_is_rejected(viewer_client):
    """Found during adversarial review: without ge=0 on the query params, a
    negative tolerance silently produced a degenerate every-item-its-own-
    group result instead of a clear validation error."""
    resp = viewer_client.get("/api/param-console/furnace-groups", params={"temp_tolerance": -5})
    assert resp.status_code == 422

    resp2 = viewer_client.get("/api/param-console/furnace-groups", params={"max_groups": 0})
    assert resp2.status_code == 422


def test_tight_tolerance_still_succeeds_when_within_max_groups(viewer_client):
    resp = viewer_client.get("/api/param-console/furnace-groups", params={"max_groups": 10})
    assert resp.status_code == 200
