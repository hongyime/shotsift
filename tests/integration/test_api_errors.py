"""API error branches + moves rollback + store filters (coverage honesty)."""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from shotsift.app.server import Settings, create_app
from shotsift.library.moves import MovesError, finish
from shotsift.library.session import SessionStore
from tests.helpers import make_jpeg, write_pair

TOKEN = "tok"


@pytest.fixture()
def env(tmp_path: Path):
    folder = tmp_path / "card"
    make_jpeg(folder / "IMG_0001.JPG", texture=True)
    (folder / "BROKEN.JPG").write_bytes(b"not a jpeg")
    settings = Settings(token=TOKEN, data_dir=tmp_path / "data", cache_dir=tmp_path / "cache", workers=1)
    app = create_app(settings)
    client = TestClient(app, base_url="http://127.0.0.1", headers={"X-Shotsift-Token": TOKEN})
    return client, app, folder


def test_api_error_branches(env):
    client, app, folder = env
    assert client.post("/api/sessions", json={"folder": "/nope-xyz"}).status_code == 400
    assert client.get("/api/sessions/999").status_code == 404
    assert client.get("/api/sessions/999/photos").status_code == 404
    assert client.get("/api/exports/999").status_code == 404
    assert client.post("/api/exports", json={"dest": "/tmp"}).status_code == 400
    assert client.post("/api/exports", json={"session_id": 999, "dest": "/tmp"}).status_code == 404
    assert (
        client.post(
            "/api/sessions/999/actions", json={"photo_ids": [], "action": "rate", "value": 3}
        ).status_code
        == 404
    )
    assert client.post("/api/sessions/999/undo", json={}).status_code == 404
    assert client.post("/api/sessions/999/accept-ai", json={}).status_code == 404
    assert client.post("/api/sessions/999/finish", json={}).status_code == 404
    assert client.post("/api/sessions/999/restore", json={}).status_code == 404

    sid = client.post("/api/sessions", json={"folder": str(folder)}).json()["id"]
    app.state.scan_threads[sid].join(timeout=60)
    # Bad action value + unknown action.
    assert (
        client.post(
            f"/api/sessions/{sid}/actions", json={"photo_ids": ["x"], "action": "explode"}
        ).status_code
        == 400
    )
    photos = client.get(f"/api/sessions/{sid}/photos?limit=100").json()["photos"]
    pid = photos[0]["pid"]
    assert (
        client.post(
            f"/api/sessions/{sid}/actions", json={"photo_ids": [pid], "action": "rate", "value": 9}
        ).status_code
        == 400
    )
    # Missing photo derivative -> 404; broken photo thumb -> 404 no preview (still listed, V3).
    assert client.get(f"/api/sessions/{sid}/photos/nope.jpg/thumb").status_code == 404
    broken = [p for p in photos if p["name"] == "BROKEN"]
    assert broken and broken[0]["preview_ok"] is False
    assert client.get(f"/api/sessions/{sid}/photos/{broken[0]['pid']}/thumb").status_code == 404
    # Browse a file path resolves to its parent.
    data = client.get("/api/browse", params={"path": str(folder / "IMG_0001.JPG")}).json()
    assert data["path"] == str(folder)


def test_store_filters_and_lists(tmp_path: Path):
    folder = tmp_path / "card"
    make_jpeg(folder / "IMG_0001.JPG")
    store = SessionStore(tmp_path / "db.sqlite")
    sid = store.create_session(str(folder))
    assert store.get_session(999) is None
    assert store.list_sessions() and store.list_sessions()[0]["id"] == sid
    assert store.undo(sid) == []  # nothing to undo
    store.close()


def test_finish_rolls_back_on_mid_move_failure(tmp_path: Path, monkeypatch):
    folder = tmp_path / "DCIM"
    write_pair(folder, "IMG_0001")
    write_pair(folder, "IMG_0002")
    store = SessionStore(tmp_path / "db.sqlite")
    sid = store.create_session(str(tmp_path))
    photos = [
        {
            "pid": "IMG_0001.CR3",
            "primary_path": str(folder / "IMG_0001.CR3"),
            "paths": [str(folder / "IMG_0001.CR3"), str(folder / "IMG_0001.JPG")],
            "rejected": True,
            "moved": False,
        },
        {
            "pid": "IMG_0002.CR3",
            "primary_path": str(folder / "IMG_0002.CR3"),
            "paths": [str(folder / "IMG_0002.CR3")],
            "rejected": True,
            "moved": False,
        },
    ]
    import shotsift.library.moves as moves_mod

    real_move = moves_mod.shutil.move
    calls = {"n": 0}

    def flaky(src, dst):
        calls["n"] += 1
        if calls["n"] == 2:
            raise OSError("simulated failure")
        return real_move(src, dst)

    monkeypatch.setattr(moves_mod.shutil, "move", flaky)
    with pytest.raises(MovesError, match="rolled back"):
        finish(store, sid, photos)
    # First file was rolled back to its original place; nothing left in _rejected.
    assert (folder / "IMG_0001.CR3").exists()
    assert not (folder / "_rejected" / "IMG_0001.CR3").exists()
    store.close()
