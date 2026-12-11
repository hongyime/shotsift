"""T51: CLI launch URL quoting and bound-socket handoff."""

from __future__ import annotations

import os
import socket
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest

import shotsift.cli as cli


def test_v51_folder_is_url_quoted(monkeypatch, capsys):
    captured = {}

    def fake_run(app, **kwargs):
        captured.update(kwargs)
        if "fd" in kwargs:
            os.close(kwargs["fd"])

    monkeypatch.setattr("uvicorn.run", fake_run)
    rc = cli.main(["--no-browser", "--folder", "/media/My Card #1 & stuff"])
    assert rc == 0
    assert "fd" in captured
    line = capsys.readouterr().out.strip()
    url = line.split()[1]
    params = parse_qs(urlsplit(url).query)
    assert params["folder"] == ["/media/My Card #1 & stuff"]
    assert params["t"]


def test_v51_occupied_explicit_port_fails_cleanly(monkeypatch):
    holder = socket.socket()
    holder.bind(("127.0.0.1", 0))
    holder.listen(1)
    called = []
    monkeypatch.setattr("uvicorn.run", lambda *a, **k: called.append(k))
    try:
        rc = cli.main(["--no-browser", "--port", str(holder.getsockname()[1])])
    finally:
        holder.close()
    assert rc == 2
    assert called == []


def test_v51_cli_binds_and_serves_on_chosen_port():
    import subprocess
    import sys
    import time
    import urllib.request

    proc = subprocess.Popen(
        [sys.executable, "-m", "shotsift", "--no-browser"],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        cwd=Path(__file__).resolve().parents[2],
    )
    try:
        line = proc.stdout.readline().strip()
        url = line.split()[1]
        parts = urlsplit(url)
        token = parse_qs(parts.query)["t"][0]
        base = f"http://127.0.0.1:{parts.port}"
        deadline = time.time() + 20
        while time.time() < deadline:
            try:
                req = urllib.request.Request(base + "/api/health", headers={"X-Shotsift-Token": token})
                with urllib.request.urlopen(req, timeout=2) as resp:
                    assert resp.status == 200
                break
            except OSError:
                time.sleep(0.2)
        else:
            pytest.fail(f"server did not answer on {base}: {line}")
    finally:
        proc.terminate()
        proc.wait(timeout=10)
