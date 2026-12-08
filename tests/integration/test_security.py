"""S1.3 / S4.3 — hostile input is rejected or neutralised; nothing leaks to disk."""
from __future__ import annotations

import io
import zipfile

import pytest
from fastapi.testclient import TestClient

from src.web.settings import Settings
from tests.helpers import photo_bytes
from tests.integration.conftest import upload


def _no_jobs_on_disk(settings: Settings) -> bool:
    jobs = settings.data_dir / "jobs"
    return not jobs.exists() or not any(jobs.iterdir())


def test_traversal_filename_stays_inside_job(client: TestClient, settings: Settings) -> None:
    resp = upload(client, [("../../../../evil.jpg", photo_bytes())])
    assert resp.status_code == 202
    job_id = resp.json()["id"]
    assert not (settings.data_dir.parent / "evil.jpg").exists()
    frame = client.get(f"/api/jobs/{job_id}/frames").json()[0]
    assert frame["original_name"] == "evil.jpg"
    with zipfile.ZipFile(io.BytesIO(client.get(f"/api/jobs/{job_id}/export.zip").content)) as zf:
        for name in zf.namelist():
            assert "/" not in name and "\\" not in name and not name.startswith(".")


def test_disguised_non_image_rejected_atomically(client: TestClient, settings: Settings) -> None:
    resp = upload(client, [("ok.jpg", photo_bytes()), ("fake.jpg", b"MZ\x90\x00 not an image")])
    assert resp.status_code == 415
    assert "fake.jpg" in resp.json()["detail"]
    assert client.get("/api/jobs").json() == []
    assert _no_jobs_on_disk(settings)


def test_disallowed_extension_rejected(client: TestClient) -> None:
    assert upload(client, [("run.exe", photo_bytes())]).status_code == 415


def test_oversize_file_rejected(client: TestClient, settings: Settings) -> None:
    big = photo_bytes(size=(1800, 1400), seed=9, fmt="PNG")
    assert len(big) > 1024 * 1024
    resp = upload(client, [("big.png", big)])
    assert resp.status_code == 413
    assert _no_jobs_on_disk(settings)


def test_too_many_files_rejected(client: TestClient) -> None:
    files = [(f"f{i}.jpg", photo_bytes(seed=i)) for i in range(7)]
    assert upload(client, files).status_code == 400


def test_no_files_rejected(client: TestClient) -> None:
    assert client.post("/api/jobs", data={"name": "x"}).status_code == 422


@pytest.mark.parametrize("job_id", ["zzz", "..%2F..%2Fetc", "0" * 32, "A" * 32])
@pytest.mark.parametrize("suffix", ["", "/frames", "/export.zip", "/export-photos.zip"])
def test_bad_or_unknown_job_ids_404(client: TestClient, job_id: str, suffix: str) -> None:
    assert client.get(f"/api/jobs/{job_id}{suffix}").status_code == 404


def test_frame_from_other_job_not_reachable(client: TestClient) -> None:
    a = upload(client, [("a.jpg", photo_bytes())]).json()["id"]
    b = upload(client, [("b.jpg", photo_bytes())]).json()["id"]
    fid = client.get(f"/api/jobs/{a}/frames").json()[0]["id"]
    assert client.get(f"/api/jobs/{b}/frames/{fid}/preview").status_code == 404
    assert client.patch(f"/api/jobs/{b}/frames/{fid}", json={"rating": 1}).status_code == 404


@pytest.mark.parametrize("path", ["/", "/api/jobs", "/healthz", "/static/app.js"])
def test_security_headers(client: TestClient, path: str) -> None:
    h = client.get(path).headers
    assert "default-src 'self'" in h["content-security-policy"]
    assert "frame-ancestors 'none'" in h["content-security-policy"]
    assert h["x-content-type-options"] == "nosniff"
    assert h["x-frame-options"] == "DENY"
    assert h["referrer-policy"] == "no-referrer"


def test_error_responses_do_not_leak_paths(client: TestClient, settings: Settings) -> None:
    body = upload(client, [("fake.jpg", b"nope")]).text
    assert str(settings.data_dir) not in body
