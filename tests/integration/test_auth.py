"""S4.2 — optional shared access token."""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from tests.helpers import photo_bytes
from tests.integration.conftest import TOKEN, upload


def test_open_mode_needs_no_auth(client: TestClient) -> None:
    assert client.get("/api/session").json() == {"auth_required": False, "authenticated": True}
    assert client.get("/api/jobs").status_code == 200


@pytest.mark.parametrize(("method", "path"), [
    ("get", "/api/jobs"),
    ("post", "/api/jobs"),
    ("get", "/api/jobs/" + "a" * 32),
    ("get", "/api/jobs/" + "a" * 32 + "/export.zip"),
    ("get", "/api/jobs/" + "a" * 32 + "/export-photos.zip"),
    ("delete", "/api/jobs/" + "a" * 32),
])
def test_protected_routes_need_auth(auth_client: TestClient, method: str, path: str) -> None:
    assert getattr(auth_client, method)(path).status_code == 401


def test_public_routes_stay_open(auth_client: TestClient) -> None:
    assert auth_client.get("/healthz").status_code == 200
    assert auth_client.get("/").status_code == 200
    assert auth_client.get("/api/session").json() == {"auth_required": True, "authenticated": False}


def test_wrong_token_rejected(auth_client: TestClient) -> None:
    assert auth_client.post("/api/session", json={"token": "nope"}).status_code == 401
    assert auth_client.get("/api/jobs").status_code == 401


def test_cookie_session_flow(auth_client: TestClient) -> None:
    resp = auth_client.post("/api/session", json={"token": TOKEN})
    assert resp.status_code == 204
    cookie = resp.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=strict" in cookie
    assert TOKEN not in resp.headers["set-cookie"]
    assert auth_client.get("/api/session").json()["authenticated"] is True
    assert upload(auth_client, [("a.jpg", photo_bytes())]).status_code == 202
    assert auth_client.delete("/api/session").status_code == 204
    auth_client.cookies.clear()
    assert auth_client.get("/api/jobs").status_code == 401


def test_bearer_token(auth_client: TestClient) -> None:
    ok = auth_client.get("/api/jobs", headers={"Authorization": "Bearer " + TOKEN})
    assert ok.status_code == 200
    bad = auth_client.get("/api/jobs", headers={"Authorization": "Bearer wrong"})
    assert bad.status_code == 401
