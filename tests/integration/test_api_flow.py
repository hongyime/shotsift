"""API integration (SPEC T9-T11, C1/C2, V4/V6): token+Host guard, session lifecycle,
actions/undo/accept-ai, finish/restore + export through the local server."""

from datetime import datetime, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from shotsift.app.server import Settings, create_app
from tests.helpers import make_jpeg

TOKEN = "test-token-123"


@pytest.fixture()
def card(tmp_path: Path) -> Path:
    folder = tmp_path / "DCIM" / "100CANON"
    t0 = datetime(2026, 5, 1, 10, 0, 0)
    for i in range(3):  # a timed burst
        make_jpeg(
            folder / f"IMG_000{i + 1}.JPG",
            captured=t0 + timedelta(seconds=i),
            color=(200 - i * 40, 120, 90),
            texture=True,
        )
    make_jpeg(folder / "IMG_0010.JPG", color=(60, 60, 200), texture=True)  # stripped EXIF
    return tmp_path / "DCIM"


@pytest.fixture()
def client_and_app(tmp_path: Path):
    settings = Settings(token=TOKEN, data_dir=tmp_path / "data", cache_dir=tmp_path / "cache", workers=1)
    app = create_app(settings)
    client = TestClient(app, base_url="http://127.0.0.1", headers={"X-Shotsift-Token": TOKEN})
    return client, app


def _wait_done(app, session_id: int) -> dict:
    thread = app.state.scan_threads.get(session_id)
    if thread is not None:
        thread.join(timeout=60)
        assert not thread.is_alive()
    store = app.state.store
    return store.get_session(session_id)


def test_health_and_guard(client_and_app):
    client, _app = client_and_app
    assert client.get("/api/health").status_code == 200
    # No token -> 401 (V4)
    bare = TestClient(client.app, base_url="http://127.0.0.1")
    assert bare.get("/api/health").status_code == 401
    # Wrong Host -> 403 (DNS rebinding, V4)
    evil = TestClient(client.app, base_url="http://evil.example.com", headers={"X-Shotsift-Token": TOKEN})
    assert evil.get("/api/health").status_code == 403


def test_browse_lists_roots(client_and_app, card: Path):
    client, _app = client_and_app
    data = client.get("/api/browse").json()
    assert data["roots"]
    data = client.get("/api/browse", params={"path": str(card)}).json()
    names = {e["name"] for e in data["entries"]}
    assert "100CANON" in names
    assert client.get("/api/browse", params={"path": "/nonexistent-xyz"}).status_code == 404


def test_session_lifecycle_v6_and_actions(client_and_app, card: Path):
    client, app = client_and_app
    created = client.post("/api/sessions", json={"folder": str(card)})
    assert created.status_code == 200
    sid = created.json()["id"]
    session = _wait_done(app, sid)
    assert session["status"] == "done", session

    page = client.get(f"/api/sessions/{sid}/photos?offset=0&limit=2").json()
    assert page["total"] == 4 and len(page["photos"]) == 2
    all_photos = client.get(f"/api/sessions/{sid}/photos?offset=0&limit=100").json()["photos"]
    # V6: scoring alone rated nothing.
    assert all(p["rating"] is None for p in all_photos)

    pid = all_photos[0]["pid"]
    rated = client.post(
        f"/api/sessions/{sid}/actions", json={"photo_ids": [pid], "action": "rate", "value": 5}
    ).json()
    assert rated["photos"][0]["rating"] == 5
    client.post(f"/api/sessions/{sid}/undo", json={})
    photo = client.get(f"/api/sessions/{sid}/photos?limit=100").json()["photos"]
    assert [p for p in photo if p["pid"] == pid][0]["rating"] is None

    accepted = client.post(f"/api/sessions/{sid}/accept-ai", json={}).json()
    assert accepted["photos"], "burst best should exist"
    assert all(p["rating"] is not None for p in accepted["photos"])

    # Thumb derivative served.
    thumb = client.get(f"/api/sessions/{sid}/photos/{pid}/thumb")
    assert thumb.status_code == 200 and thumb.content[:2] == b"\xff\xd8"


def test_finish_restore_and_export_via_api(client_and_app, card: Path, tmp_path: Path):
    client, app = client_and_app
    sid = client.post("/api/sessions", json={"folder": str(card)}).json()["id"]
    _wait_done(app, sid)
    photos = client.get(f"/api/sessions/{sid}/photos?limit=100").json()["photos"]
    target = photos[0]
    client.post(
        f"/api/sessions/{sid}/actions", json={"photo_ids": [target["pid"]], "action": "rate", "value": 4}
    )
    client.post(f"/api/sessions/{sid}/actions", json={"photo_ids": [target["pid"]], "action": "reject"})

    finished = client.post(f"/api/sessions/{sid}/finish", json={})
    assert finished.status_code == 200, finished.text
    rejected_dir = card / "100CANON" / "_rejected"
    assert rejected_dir.exists()
    restored = client.post(f"/api/sessions/{sid}/restore", json={})
    assert restored.status_code == 200
    assert Path(target["primary_path"]).exists()  # restored to its original path (pid is stem-based since V28)

    dest = tmp_path / "exports"
    job = client.post(
        "/api/exports",
        json={
            "session_id": sid,
            "dest": str(dest),
            "event_name": "Test Event",
            "min_rating": 3,
            "kinds": "jpeg",
            "resolve_mode": "never",
        },
    ).json()
    import time

    for _ in range(100):
        cur = client.get(f"/api/exports/{job['id']}").json()
        if cur["status"] != "running":
            break
        time.sleep(0.1)
    assert cur["status"] == "done", cur
    assert (dest / "Test_Event" / "manifest.csv").exists()
    assert (dest / "Test_Event" / "SHOTSIFT-EXPORT.txt").exists()

    docs = client.get("/api/export-docs?kind=jpeg").json()
    assert "Exports" in docs["text"]


def test_v28_reopen_rescans_new_and_removed_files(client_and_app, card: Path):
    client, app = client_and_app
    sid = client.post("/api/sessions", json={"folder": str(card)}).json()["id"]
    _wait_done(app, sid)
    first = client.get(f"/api/sessions/{sid}/photos").json()["photos"][0]
    client.post(f"/api/sessions/{sid}/actions", json={"photo_ids": [first["pid"]], "action": "rate", "value": 5})

    make_jpeg(card / "100CANON" / "IMG_9999.JPG", texture=True)
    client.post("/api/sessions", json={"folder": str(card)})
    _wait_done(app, sid)
    photos = {p["pid"]: p for p in client.get(f"/api/sessions/{sid}/photos?limit=100").json()["photos"]}
    assert "100CANON/IMG_9999" in photos
    assert photos[first["pid"]]["rating"] == 5  # V7: rescan preserves ratings

    (card / "100CANON" / "IMG_9999.JPG").unlink()
    client.post("/api/sessions", json={"folder": str(card)})
    _wait_done(app, sid)
    pids = {p["pid"] for p in client.get(f"/api/sessions/{sid}/photos?limit=100").json()["photos"]}
    assert "100CANON/IMG_9999" not in pids


def test_v28_old_format_rows_wiped_on_rescan(client_and_app, card: Path):
    client, app = client_and_app
    sid = client.post("/api/sessions", json={"folder": str(card)}).json()["id"]
    _wait_done(app, sid)
    store = app.state.store
    from shotsift.core.discover import Photo as _Photo
    from shotsift.core.metadata import PhotoMeta as _Meta
    from shotsift.core.scoring import ScoredPhoto as _Scored

    jpg = card / "100CANON" / "IMG_0001.JPG"
    store.upsert_scored(
        sid,
        [
            _Scored(
                photo=_Photo(pid="100CANON/IMG_0001.JPG", folder=str(card), jpeg_path=str(jpg), name="IMG_0001"),
                meta=_Meta(source="pillow"),
            )
        ],
    )
    store.apply_action(sid, ["100CANON/IMG_0001.JPG"], "rate", 4)
    client.post("/api/sessions", json={"folder": str(card)})
    _wait_done(app, sid)
    assert store.get_photo(sid, "100CANON/IMG_0001.JPG") is None  # wiped fresh (Bryan decision)
    assert store.get_photo(sid, "100CANON/IMG_0001") is not None


def test_v28_second_open_while_scanning_starts_no_new_scan(client_and_app, card: Path):
    import threading

    client, app = client_and_app
    sid = client.post("/api/sessions", json={"folder": str(card)}).json()["id"]
    _wait_done(app, sid)
    gate = threading.Event()
    dummy = threading.Thread(target=gate.wait, daemon=True)
    dummy.start()
    app.state.scan_threads[sid] = dummy
    try:
        resp = client.post("/api/sessions", json={"folder": str(card)})
        assert resp.json()["id"] == sid
        assert app.state.scan_threads[sid] is dummy
    finally:
        gate.set()
        dummy.join(timeout=5)


def test_v38_bootstrap_sets_cookie_post_needs_cookie_or_header(client_and_app, card: Path):
    client, app = client_and_app
    sid = client.post("/api/sessions", json={"folder": str(card)}).json()["id"]
    _wait_done(app, sid)

    fresh = TestClient(app, base_url="http://127.0.0.1")
    denied = fresh.post(f"/api/sessions/{sid}/actions?t={TOKEN}", json={"photo_ids": [], "action": "clear"})
    assert denied.status_code == 401
    boot = fresh.get(f"/api/health?t={TOKEN}")
    assert boot.status_code == 200
    assert "shotsift_token=" in boot.headers.get("set-cookie", "")
    assert "httponly" in boot.headers.get("set-cookie", "").lower()
    allowed = fresh.post(
        f"/api/sessions/{sid}/actions?t={TOKEN}", json={"photo_ids": [], "action": "clear"}
    )
    assert allowed.status_code == 200


def test_v38_frontend_carries_no_token_in_urls_or_storage():
    js = Path("shotsift/app/static/js/api.js").read_text(encoding="utf-8")
    assert "sessionStorage" not in js
    assert "?t=" not in js


def test_v30_second_export_to_same_dest_is_409(client_and_app, card: Path, tmp_path: Path, monkeypatch):
    import threading
    import time

    import shotsift.app.routes.exports as exports_mod

    client, app = client_and_app
    sid = client.post("/api/sessions", json={"folder": str(card)}).json()["id"]
    _wait_done(app, sid)
    gate = threading.Event()

    def slow_export(*args, **kwargs):
        gate.wait(timeout=30)
        return {"event_dir": str(tmp_path / "o" / "evt"), "exported": 0, "photos": 0, "failures": [], "resumed": 0}

    monkeypatch.setattr(exports_mod, "run_export", slow_export)
    body = {"session_id": sid, "dest": str(tmp_path / "o"), "event_name": "evt", "min_rating": 3, "kinds": "jpeg", "resolve_mode": "never"}
    first = client.post("/api/exports", json=body)
    assert first.status_code == 200, first.text
    second = client.post("/api/exports", json=body)
    assert second.status_code == 409
    gate.set()
    for _ in range(100):
        if client.get(f"/api/exports/{first.json()['id']}").json()["status"] == "done":
            break
        time.sleep(0.05)


def test_v30_finish_while_locked_is_409(client_and_app, card: Path):
    client, app = client_and_app
    sid = client.post("/api/sessions", json={"folder": str(card)}).json()["id"]
    _wait_done(app, sid)
    assert app.state.finish_lock.acquire(blocking=False)
    try:
        assert client.post(f"/api/sessions/{sid}/finish", json={}).status_code == 409
        assert client.post(f"/api/sessions/{sid}/restore", json={}).status_code == 409
    finally:
        app.state.finish_lock.release()
    assert client.post(f"/api/sessions/{sid}/finish", json={}).status_code == 200


def test_cli_parser_and_version():
    import subprocess
    import sys

    out = subprocess.run(
        [sys.executable, "-m", "shotsift", "--version"],
        capture_output=True,
        text=True,
        cwd=Path(__file__).resolve().parents[2],
    )
    assert out.returncode == 0 and "shotsift 0.3.0" in out.stdout
    out = subprocess.run(
        [sys.executable, "-m", "shotsift", "--help"],
        capture_output=True,
        text=True,
        cwd=Path(__file__).resolve().parents[2],
    )
    assert "--folder" in out.stdout and "--no-browser" in out.stdout
