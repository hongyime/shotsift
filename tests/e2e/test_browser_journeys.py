"""E2E: real server subprocess + Playwright Chromium journeys (SPEC T12-T16)."""

from __future__ import annotations

import os
import socket
import subprocess
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path

import pytest
from playwright.sync_api import sync_playwright

from tests.helpers import make_jpeg

pytestmark = pytest.mark.e2e

ROOT = Path(__file__).resolve().parents[2]
TOKEN = "e2e-token"


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


@pytest.fixture(scope="module")
def server(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("e2e")
    card = tmp / "DCIM" / "100CANON"
    t0 = datetime(2026, 5, 1, 10, 0, 0)
    for i in range(3):  # burst of 3
        make_jpeg(
            card / f"IMG_000{i + 1}.JPG",
            captured=t0 + timedelta(seconds=i),
            color=(190 - i * 50, 130, 90),
            texture=True,
        )
    make_jpeg(card / "IMG_0010.JPG", color=(70, 90, 210), texture=True)
    make_jpeg(card / "IMG_0011.JPG", color=(90, 200, 90), texture=True)

    runner = tmp / "run_server.py"
    runner.write_text(
        "import sys\n"
        f"sys.path.insert(0, {str(ROOT)!r})\n"
        "from pathlib import Path\n"
        "from shotsift.app.server import Settings, create_app\n"
        "import uvicorn\n"
        f"settings = Settings(token={TOKEN!r}, data_dir=Path({str(tmp / 'data')!r}), "
        f"cache_dir=Path({str(tmp / 'cache')!r}), workers=1)\n"
        f"uvicorn.run(create_app(settings), host='127.0.0.1', port={_free_port()})\n"
    )
    port = int(runner.read_text().rsplit("port=", 1)[1].rstrip(")\n"))
    env = {**os.environ}
    proc = subprocess.Popen(
        [sys.executable, str(runner)], cwd=ROOT, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
    )
    base = f"http://127.0.0.1:{port}"
    try:
        import urllib.request

        deadline = time.time() + 30
        while time.time() < deadline:
            try:
                req = urllib.request.Request(base + "/api/health", headers={"X-Shotsift-Token": TOKEN})
                with urllib.request.urlopen(req, timeout=2) as resp:
                    if resp.status == 200:
                        break
            except Exception:
                time.sleep(0.3)
        yield base, card
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()


@pytest.fixture(scope="module")
def browser_page(server):
    base, _card = server
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1400, "height": 900})
        yield page
        browser.close()


def _open_card_via_picker(page, base, card: Path):
    page.goto(f"{base}/?t={TOKEN}")
    page.click("#openFolderBtn")
    page.wait_for_selector("#browseModal:not([hidden])")
    page.evaluate(
        """(path) => {
          const input = document.getElementById('browsePathInput');
          input.value = path;
          input.dispatchEvent(new Event('change', {bubbles: true}));
        }""",
        str(card.parent),
    )
    page.click("#browseOpenBtn")
    page.wait_for_selector(".card", timeout=60_000)


def test_picker_to_grid_keyboard_loupe_compare(browser_page, server):
    base, card = server
    page = browser_page
    _open_card_via_picker(page, base, card)

    # Grid virtualisation surface exists and cards rendered.
    cards = page.locator(".card").count()
    assert 0 < cards <= 300

    # Keyboard rate the first card.
    page.keyboard.press("1")
    page.wait_for_selector(".card.focused .stars:text-matches('★')", timeout=10_000)

    # Loupe with L, back with G.
    page.keyboard.press("l")
    page.wait_for_selector("#loupeView:not([hidden])")
    page.keyboard.press("g")
    page.wait_for_selector("#gridScroll:not([hidden])")

    # Compare the burst with C (first photo is in the timed burst).
    page.keyboard.press("Home")  # no-op guard
    page.evaluate("window.scrollTo(0, 100000)")
    page.keyboard.press("g")
    page.keyboard.press("c")
    page.wait_for_selector("#compareView:not([hidden])")
    assert page.locator(".compareFrame").count() >= 1

    # Cheat sheet with ?
    page.keyboard.press("?")
    page.wait_for_selector("#cheatSheet:not([hidden])")
    page.keyboard.press("Escape")
    assert page.locator("#cheatSheet").is_hidden()


def test_folder_url_param_opens_session(browser_page, server):
    # Regression (found on deploy): stripping ?t= must preserve ?folder= (CLI --folder flow).
    base, card = server
    page = browser_page
    page.goto(f"{base}/?t={TOKEN}&folder={card}")
    page.wait_for_selector(".card", timeout=60_000)
    assert page.locator(".card").count() > 0
    assert "folder=" in page.url and "t=" not in page.url.split("folder=")[0].split("?", 1)[-1]
