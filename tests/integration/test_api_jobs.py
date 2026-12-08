"""E1–E3, S4.1, S5.1 — HTTP API through FastAPI with the real pipeline and SQLite."""
from __future__ import annotations

import io
import zipfile

import cv2
import numpy as np
import pytest
from fastapi.testclient import TestClient

from src.web.app import create_app
from src.web.settings import Settings
from src.web.store import Store
from tests.integration.conftest import burst_files, upload


def test_upload_processes_job_to_done(client: TestClient) -> None:
    resp = upload(client, burst_files(), name="Night Festival")
    assert resp.status_code == 202
    body = resp.json()
    assert len(body["id"]) == 32
    job = client.get("/api/jobs/" + body["id"]).json()
    assert job["name"] == "Night Festival"
    assert job["status"] == "done"
    assert job["upload_count"] == 4
    assert job["summary"]["burst_count"] == 2
    assert job["summary"]["keeper_count"] >= 1
    assert job["summary"]["unreadable_frame_count"] == 0


def test_blank_name_gets_a_default(client: TestClient) -> None:
    job_id = upload(client, burst_files()[:1], name="  ").json()["id"]
    assert client.get("/api/jobs/" + job_id).json()["name"].startswith("Event ")


def test_jobs_list_newest_first(client: TestClient) -> None:
    a = upload(client, burst_files()[:1], name="A").json()["id"]
    b = upload(client, burst_files()[:1], name="B").json()["id"]
    ids = [j["id"] for j in client.get("/api/jobs").json()]
    assert ids[:2] == [b, a]


def test_frames_grouped_with_best_flagged(client: TestClient, done_job: dict) -> None:
    frames = client.get(f"/api/jobs/{done_job['id']}/frames").json()
    assert len(frames) == 4
    by_name = {f["original_name"]: f for f in frames}
    assert by_name["burst_sharp.jpg"]["is_best"] is True
    assert by_name["burst_soft.jpg"]["is_best"] is False
    assert by_name["burst_sharp.jpg"]["burst_id"] == by_name["burst_dark.jpg"]["burst_id"]
    for key in ("id", "keeper_score", "focus_score", "face_count", "blink", "star_rating",
                "effective_rating", "override_rating", "captured_at", "preview_url"):
        assert key in by_name["lone.jpg"]
    burst_ids = [f["burst_id"] for f in frames]
    assert burst_ids == sorted(burst_ids)


def test_preview_is_a_jpeg(client: TestClient, done_job: dict) -> None:
    frame = client.get(f"/api/jobs/{done_job['id']}/frames").json()[0]
    resp = client.get(frame["preview_url"])
    assert resp.status_code == 200
    assert resp.headers["content-type"] == "image/jpeg"
    img = cv2.imdecode(np.frombuffer(resp.content, np.uint8), cv2.IMREAD_COLOR)
    assert img is not None and max(img.shape[:2]) <= 1280


def test_override_rating_persists_and_resets(client: TestClient, done_job: dict) -> None:
    base = f"/api/jobs/{done_job['id']}/frames"
    frame = next(f for f in client.get(base).json() if f["original_name"] == "burst_soft.jpg")
    resp = client.patch(f"{base}/{frame['id']}", json={"rating": 5})
    assert resp.status_code == 200
    assert resp.json()["effective_rating"] == 5
    again = next(f for f in client.get(base).json() if f["id"] == frame["id"])
    assert again["override_rating"] == 5
    reset = client.patch(f"{base}/{frame['id']}", json={"rating": None}).json()
    assert reset["override_rating"] is None
    assert reset["effective_rating"] == frame["star_rating"]


@pytest.mark.parametrize("bad", [6, -1, "five"])
def test_override_rejects_bad_rating(client: TestClient, done_job: dict, bad) -> None:
    frame = client.get(f"/api/jobs/{done_job['id']}/frames").json()[0]
    resp = client.patch(f"/api/jobs/{done_job['id']}/frames/{frame['id']}", json={"rating": bad})
    assert resp.status_code == 422


def test_override_unknown_frame_404(client: TestClient, done_job: dict) -> None:
    assert client.patch(f"/api/jobs/{done_job['id']}/frames/999999", json={"rating": 3}).status_code == 404


def test_export_zip_reflects_overrides(client: TestClient, done_job: dict) -> None:
    base = f"/api/jobs/{done_job['id']}"
    soft = next(f for f in client.get(base + "/frames").json() if f["original_name"] == "burst_soft.jpg")
    client.patch(f"{base}/frames/{soft['id']}", json={"rating": 5})
    resp = client.get(base + "/export.zip")
    assert resp.status_code == 200
    assert resp.headers["content-type"] == "application/zip"
    assert "attachment" in resp.headers["content-disposition"]
    with zipfile.ZipFile(io.BytesIO(resp.content)) as zf:
        expected = ["burst_sharp.jpg.xmp", "burst_soft.jpg.xmp", "burst_dark.jpg.xmp", "lone.jpg.xmp"]
        assert sorted(zf.namelist()) == sorted([*expected, "summary.json"])
        assert 'xmp:Rating="5"' in zf.read("burst_soft.jpg.xmp").decode()


def test_export_requires_finished_job(client: TestClient, settings: Settings) -> None:
    store = Store(settings.data_dir / "shotsift.db")
    job = store.create_job("pending", 0)
    assert client.get(f"/api/jobs/{job.id}/export.zip").status_code == 409


def test_delete_removes_everything(client: TestClient, done_job: dict, settings: Settings) -> None:
    job_dir = settings.data_dir / "jobs" / done_job["id"]
    assert job_dir.exists()
    assert client.delete("/api/jobs/" + done_job["id"]).status_code == 204
    assert not job_dir.exists()
    assert client.get("/api/jobs/" + done_job["id"]).status_code == 404
    assert client.delete("/api/jobs/" + done_job["id"]).status_code == 404


def test_pipeline_failure_marks_job_failed(client: TestClient, monkeypatch) -> None:
    import src.web.jobs as jobs

    def boom(*_a, **_k):
        raise RuntimeError("secret internal detail")

    monkeypatch.setattr(jobs, "score_paths", boom)
    job_id = upload(client, burst_files()[:1]).json()["id"]
    job = client.get("/api/jobs/" + job_id).json()
    assert job["status"] == "failed"
    assert job["error"] == "Processing failed. Check the server log."


def test_restart_recovers_interrupted_jobs(settings: Settings) -> None:
    settings.data_dir.mkdir(parents=True)
    store = Store(settings.data_dir / "shotsift.db")
    store.init()
    job = store.create_job("stuck", 1)
    store.set_status(job.id, "processing")
    with TestClient(create_app(settings)) as c:
        body = c.get("/api/jobs/" + job.id).json()
    assert body["status"] == "failed"


def test_health_and_readiness(client: TestClient, settings: Settings) -> None:
    health = client.get("/healthz")
    assert health.status_code == 200
    assert health.json()["status"] == "ok"
    assert "version" in health.json()
    assert client.get("/readyz").status_code == 200
    import shutil
    shutil.rmtree(settings.data_dir)
    assert client.get("/readyz").status_code == 503


def test_ui_shell_and_assets_served(client: TestClient) -> None:
    page = client.get("/")
    assert page.status_code == 200
    assert "text/html" in page.headers["content-type"]
    assert "ShotSift" in page.text
    for asset in ("/static/app.js", "/static/app.css"):
        assert client.get(asset).status_code == 200


# --- S3.2 photo export for DaVinci Resolve -----------------------------------------------------

def test_photo_export_default_includes_picks(client: TestClient, done_job: dict, settings: Settings) -> None:
    resp = client.get(f"/api/jobs/{done_job['id']}/export-photos.zip")
    assert resp.status_code == 200
    assert resp.headers["content-type"] == "application/zip"
    assert "attachment" in resp.headers["content-disposition"]
    with zipfile.ZipFile(io.BytesIO(resp.content)) as zf:
        names = zf.namelist()
        assert any(n.endswith("/burst_sharp.jpg") for n in names)
        assert "Gala/resolve_metadata.csv" in names
        sharp = next(n for n in names if n.endswith("/burst_sharp.jpg"))
        assert cv2.imdecode(np.frombuffer(zf.read(sharp), np.uint8), cv2.IMREAD_COLOR) is not None
    tmp = settings.data_dir / "tmp"
    assert not tmp.exists() or not any(tmp.iterdir())


def test_photo_export_respects_overrides_and_min_rating(client: TestClient, done_job: dict) -> None:
    base = f"/api/jobs/{done_job['id']}"
    soft = next(f for f in client.get(base + "/frames").json() if f["original_name"] == "burst_soft.jpg")
    client.patch(f"{base}/frames/{soft['id']}", json={"rating": 5})
    resp = client.get(base + "/export-photos.zip", params={"min_rating": 5})
    with zipfile.ZipFile(io.BytesIO(resp.content)) as zf:
        photos = [n for n in zf.namelist() if n.endswith(".jpg")]
    assert "Gala/5 stars/burst_soft.jpg" in photos


@pytest.mark.parametrize("bad", ["6", "-1", "x"])
def test_photo_export_rejects_bad_min_rating(client: TestClient, done_job: dict, bad: str) -> None:
    resp = client.get(f"/api/jobs/{done_job['id']}/export-photos.zip", params={"min_rating": bad})
    assert resp.status_code == 422


def test_photo_export_nothing_matches(client: TestClient, done_job: dict) -> None:
    base = f"/api/jobs/{done_job['id']}"
    for f in client.get(base + "/frames").json():
        client.patch(f"{base}/frames/{f['id']}", json={"rating": 1})
    resp = client.get(base + "/export-photos.zip", params={"min_rating": 2})
    assert resp.status_code == 409
    assert "No photos" in resp.json()["detail"]


def test_photo_export_requires_finished_job(client: TestClient, settings: Settings) -> None:
    store = Store(settings.data_dir / "shotsift.db")
    job = store.create_job("pending", 0)
    assert client.get(f"/api/jobs/{job.id}/export-photos.zip").status_code == 409
