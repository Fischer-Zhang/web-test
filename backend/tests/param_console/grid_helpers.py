"""Builds save requests in exactly the shape the front end sends them
(frontend/src/features/param-console/utils/gridRows.ts), so these tests
exercise what a real page does. That matters: 退火客製 could not save *any*
edit for a while, and no test noticed because the hand-written payloads
carried columns that the page never sends.
"""

from __future__ import annotations

from typing import Any

CSRF_HEADERS = {"X-Requested-With": "web"}


def fields_of(client, grid_code: str) -> list[dict[str, Any]]:
    resp = client.get(f"/api/param-console/grids/{grid_code}/schema")
    assert resp.status_code == 200, resp.text
    return resp.json()["fields"]


def rows_of(client, grid_code: str) -> list[dict[str, Any]]:
    resp = client.get(f"/api/param-console/grids/{grid_code}")
    assert resp.status_code == 200, resp.text
    return resp.json()["rows"]


def new_row(client, grid_code: str, **values: Any) -> dict[str, Any]:
    """What 新增一列 + typing `values` sends: every insertable column, "" for
    the ones left blank and 啟用 for the status."""
    payload: dict[str, Any] = {}
    for f in fields_of(client, grid_code):
        if f["edit_mode"] in ("Y", "NEW"):
            payload[f["column_name"]] = "啟用" if f["data_type"] == "A" else ""
    unknown = set(values) - set(payload)
    assert not unknown, f"not insertable: {unknown}"
    payload.update(values)
    return {"is_new": True, "values": payload}


def edit_of(client, grid_code: str, loaded: dict[str, Any], **changes: Any) -> dict[str, Any]:
    """What changing some cells of a loaded row sends: every editable column
    in `values` -- but not the identifying ones -- and those plus the
    identifying ones, as loaded, in `snapshot`."""
    fields = fields_of(client, grid_code)
    editable = [f["column_name"] for f in fields if f["edit_mode"] == "Y"]
    keys = [f["column_name"] for f in fields if f["is_key"]]
    unknown = set(changes) - set(editable)
    assert not unknown, f"not editable: {unknown}"
    return {
        "is_new": False,
        "values": {c: changes.get(c, loaded[c]) for c in editable},
        "snapshot": {c: loaded[c] for c in [*keys, *editable]},
    }


def save(client, grid_code: str, *rows: dict[str, Any]):
    return client.post(
        f"/api/param-console/grids/{grid_code}", json={"rows": list(rows)}, headers=CSRF_HEADERS
    )
