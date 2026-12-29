from __future__ import annotations


def test_requires_login(client):
    resp = client.get("/api/param-console/lookups/statuses")
    assert resp.status_code == 401


def test_static_lists(viewer_client):
    resp = viewer_client.get("/api/param-console/lookups/statuses")
    assert resp.json() == ["使用中", "停用"]

    resp = viewer_client.get("/api/param-console/lookups/hardness-units")
    assert resp.json() == ["HRB", "HRC"]

    resp = viewer_client.get("/api/param-console/lookups/elements")
    assert resp.json()[0] == "C"
    assert "N" in resp.json()


def test_unknown_name_404s(viewer_client):
    resp = viewer_client.get("/api/param-console/lookups/no-such-list")
    assert resp.status_code == 404


def test_standards_is_a_distinct_live_query(viewer_client):
    resp = viewer_client.get("/api/param-console/lookups/standards")
    assert resp.status_code == 200
    values = resp.json()
    assert len(values) == len(set(values))  # DISTINCT, no duplicates
