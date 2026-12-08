"""Smoke suite for any running deployment.

SHOTSIFT_BASE_URL=http://host:8080 [SHOTSIFT_SMOKE_TOKEN=...] pytest -m smoke --no-cov
Creates one tiny event, checks the full round trip, then deletes it.
"""
from __future__ import annotations

import io
import os
import time
import zipfile

import httpx
import pytest

from tests.helpers import BURST_START, photo_bytes

pytestmark = pytest.mark.smoke

BASE = os.environ.get("SHOTSIFT_BASE_URL", "").rstrip("/")
TOKEN = os.environ.get("SHOTSIFT_SMOKE_TOKEN", "")


@pytest.fixture(scope="module")
def http() -> httpx.Client:
    if not BASE:
        pytest.skip("SHOTSIFT_BASE_URL not set")
    headers = {"Authorization": "Bearer " + TOKEN} if TOKEN else {}
    with httpx.Client(base_url=BASE, headers=headers, timeout=30) as c:
        yield c


def test_liveness(http: httpx.Client) -> None:
    resp = http.get("/healthz")
    assert resp.status_code == 200
    assert resp.json()["status"] == "ok"


def test_readiness(http: httpx.Client) -> None:
    assert http.get("/readyz").status_code == 200


def test_ui_served_with_security_headers(http: httpx.Client) -> None:
    resp = http.get("/")
    assert resp.status_code == 200
    assert "ShotSift" in resp.text
    assert "frame-ancestors 'none'" in resp.headers["content-security-policy"]
    assert http.get("/static/app.js").status_code == 200


def test_one_photo_round_trip(http: httpx.Client) -> None:
    resp = http.post("/api/jobs", data={"name": "smoke-test"},
                     files=[("files", ("smoke.jpg", photo_bytes(taken_at=BURST_START), "image/jpeg"))])
    assert resp.status_code == 202, resp.text
    job_id = resp.json()["id"]
    try:
        deadline = time.monotonic() + 120
        while True:
            job = http.get(f"/api/jobs/{job_id}").json()
            if job["status"] in ("done", "failed") or time.monotonic() > deadline:
                break
            time.sleep(0.5)
        assert job["status"] == "done", job
        frames = http.get(f"/api/jobs/{job_id}/frames").json()
        assert len(frames) == 1
        assert http.get(frames[0]["preview_url"]).headers["content-type"] == "image/jpeg"
        export = http.get(f"/api/jobs/{job_id}/export.zip")
        with zipfile.ZipFile(io.BytesIO(export.content)) as zf:
            assert "smoke.jpg.xmp" in zf.namelist()
    finally:
        assert http.delete(f"/api/jobs/{job_id}").status_code == 204
    assert http.get(f"/api/jobs/{job_id}").status_code == 404
