from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from src.web.app import create_app
from src.web.settings import Settings
from tests.helpers import BURST_START, photo_bytes

TOKEN = "s3cret-token-for-tests"


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return Settings(data_dir=tmp_path / "data", max_upload_mb=1, max_files=6)


@pytest.fixture
def client(settings: Settings) -> Iterator[TestClient]:
    with TestClient(create_app(settings)) as c:
        yield c


@pytest.fixture
def auth_client(tmp_path: Path) -> Iterator[TestClient]:
    s = Settings(data_dir=tmp_path / "data", access_token=TOKEN)
    with TestClient(create_app(s)) as c:
        yield c


def burst_files() -> list[tuple[str, bytes]]:
    from datetime import timedelta
    return [
        ("burst_sharp.jpg", photo_bytes(kind="sharp", taken_at=BURST_START, seed=1)),
        ("burst_soft.jpg", photo_bytes(kind="soft", taken_at=BURST_START + timedelta(seconds=1), seed=2)),
        ("burst_dark.jpg", photo_bytes(kind="dark", taken_at=BURST_START + timedelta(seconds=2), seed=3)),
        ("lone.jpg", photo_bytes(kind="sharp", taken_at=BURST_START + timedelta(minutes=1), seed=4)),
    ]


def upload(client: TestClient, files: list[tuple[str, bytes]], name: str = "Gala"):
    return client.post(
        "/api/jobs",
        data={"name": name},
        files=[("files", (fname, data, "image/jpeg")) for fname, data in files],
    )


@pytest.fixture
def done_job(client: TestClient) -> dict:
    resp = upload(client, burst_files())
    assert resp.status_code == 202, resp.text
    job = client.get("/api/jobs/" + resp.json()["id"]).json()
    assert job["status"] == "done", job
    return job
