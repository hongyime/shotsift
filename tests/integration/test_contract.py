"""Contract — the OpenAPI document exposes every public route with its methods."""
from __future__ import annotations

from fastapi.testclient import TestClient

EXPECTED = {
    "/healthz": {"get"},
    "/readyz": {"get"},
    "/api/session": {"get", "post", "delete"},
    "/api/jobs": {"get", "post"},
    "/api/jobs/{job_id}": {"get", "delete"},
    "/api/jobs/{job_id}/frames": {"get"},
    "/api/jobs/{job_id}/frames/{frame_id}": {"patch"},
    "/api/jobs/{job_id}/frames/{frame_id}/preview": {"get"},
    "/api/jobs/{job_id}/export.zip": {"get"},
    "/api/jobs/{job_id}/export-photos.zip": {"get"},
}


def test_openapi_routes(client: TestClient) -> None:
    spec = client.get("/openapi.json").json()
    paths = {p: set(ops) for p, ops in spec["paths"].items()}
    for path, methods in EXPECTED.items():
        assert path in paths, path
        assert methods <= paths[path], (path, paths[path])


def test_interactive_docs_disabled(client: TestClient) -> None:
    assert client.get("/docs").status_code == 404
