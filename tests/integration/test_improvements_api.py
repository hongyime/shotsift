"""T25-T33 API integration: estimate (C7), state (C8), history/redo (C9),
cache admin (C10), sort param (C11)."""

from datetime import datetime, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from shotsift.app.server import Settings, create_app
from tests.helpers import make_jpeg

TOKEN = "tok-imp"


@pytest.fixture()
def env(tmp_path: Path):
    folder = tmp_path / "DCIM" / "100CANON"
    t0 = datetime(2026, 5, 1, 10, 0, 0)
    for i in range(3):
        make_jpeg(
            folder / f"IMG_000{i + 1}.JPG",
            captured=t0 + timedelta(seconds=i),
            color=(200 - i * 40, 120, 90),
            texture=True,
        )
    make_jpeg(folder / "IMG_0010.JPG", color=(60, 60, 200), texture=True)
    settings = Settings(token=TOKEN, data_dir=tmp_path / "data", cache_dir=tmp_path / "cache", workers=1)
    app = create_app(settings)
    client = TestClient(app, base_url="http://127.0.0.1", headers={"X-Shotsift-Token": TOKEN})
    sid = client.post("/api/sessions", json={"folder": str(tmp_path / "DCIM")}).json()["id"]
    app.state.scan_threads[sid].join(timeout=60)
    return client, app, sid


def _photos(client, sid, **kw):
    qs = "&".join(f"{k}={v}" for k, v in kw.items())
    return client.get(f"/api/sessions/{sid}/photos?limit=100" + (f"&{qs}" if qs else "")).json()["photos"]


def test_export_estimate_endpoint(env):
    client, _app, sid = env
    photos = _photos(client, sid)
    client.post(
        f"/api/sessions/{sid}/actions", json={"photo_ids": [photos[0]["pid"]], "action": "rate", "value": 5}
    )
    est = client.get(f"/api/export-estimate?session_id={sid}&min_rating=4&kinds=jpeg&resolve_mode=never")
    assert est.status_code == 200
    body = est.json()
    assert body["photos"] == 1 and body["files_by_kind"]["jpeg"] == 1 and body["tiff_count"] == 0
    assert client.get("/api/export-estimate?session_id=999").status_code == 404
    assert client.get(f"/api/export-estimate?session_id={sid}&kinds=bogus").status_code == 400


def test_session_state_roundtrip(env):
    client, _app, sid = env
    photos = _photos(client, sid)
    pid = photos[1]["pid"]
    resp = client.post(
        f"/api/sessions/{sid}/state", json={"current_pid": pid, "view": "loupe", "selected_pids": [pid]}
    )
    assert resp.status_code == 200
    got = client.get(f"/api/sessions/{sid}").json()
    assert got["current_pid"] == pid and got["view"] == "loupe" and got["selected_pids"] == [pid]
    assert (
        client.post(
            f"/api/sessions/{sid}/state", json={"current_pid": pid, "view": "bogus", "selected_pids": []}
        ).status_code
        == 400
    )
    assert (
        client.post(
            "/api/sessions/999/state", json={"current_pid": "", "view": "grid", "selected_pids": []}
        ).status_code
        == 404
    )


def test_sort_param_matches_keeper_order(env):
    client, _app, sid = env
    plain = _photos(client, sid)
    asc = _photos(client, sid, sort="keeper_asc")
    desc = _photos(client, sid, sort="keeper_desc")
    assert [p["pid"] for p in asc] == [
        p["pid"] for p in sorted(plain, key=lambda p: (p["keeper_score"], p["pid"]))
    ]
    assert [p["pid"] for p in desc] == [
        p["pid"] for p in sorted(plain, key=lambda p: (-p["keeper_score"], p["pid"]))
    ]


def test_history_and_redo_endpoints(env):
    client, _app, sid = env
    photos = _photos(client, sid)
    pid = photos[0]["pid"]
    client.post(f"/api/sessions/{sid}/actions", json={"photo_ids": [pid], "action": "rate", "value": 4})
    hist = client.get(f"/api/sessions/{sid}/actions/history").json()["batches"]
    assert hist and hist[0]["action"] == "rate" and hist[0]["count"] == 1 and hist[0]["undone"] is False
    client.post(f"/api/sessions/{sid}/undo", json={})
    hist = client.get(f"/api/sessions/{sid}/actions/history").json()["batches"]
    assert hist[0]["undone"] is True
    client.post(f"/api/sessions/{sid}/redo", json={})
    rated = [p for p in _photos(client, sid) if p["pid"] == pid][0]
    assert rated["rating"] == 4
    assert client.get("/api/sessions/999/actions/history").status_code == 404
    assert client.post("/api/sessions/999/redo", json={}).status_code == 404


def test_cache_admin_endpoints(env):
    client, _app, sid = env
    photos = _photos(client, sid)
    pid = photos[0]["pid"]
    assert client.get(f"/api/sessions/{sid}/photos/{pid}/thumb").status_code == 200
    stats = client.get("/api/cache/stats").json()
    assert stats["thumbs"]["files"] >= 1 and stats["thumbs"]["bytes"] > 0
    assert client.post("/api/cache/clear", json={"kind": "bogus"}).status_code == 400
    cleared = client.post("/api/cache/clear", json={"kind": "thumbs"}).json()
    assert cleared["cleared"]["thumbs"]["files"] >= 1
    assert client.get("/api/cache/stats").json()["thumbs"]["files"] == 0
    # Session still intact after cache clear.
    assert _photos(client, sid)
