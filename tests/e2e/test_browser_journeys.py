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
    page.route("**/photos?*", lambda r: (page.wait_for_timeout(1500), r.continue_()))  # REPRO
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
    page.wait_for_function("() => document.body.classList.contains('deck')", timeout=60_000)
    # "deck" appears before photos load; loading restores the saved view, so wait for Ready.
    page.wait_for_function("() => document.getElementById('appStatus').textContent.startsWith('Ready')", timeout=60_000)
    page.keyboard.press("g")  # a resumed session may reopen in Loupe/Compare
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


def test_range_select_bulk_rate_one_undo(browser_page, server):
    base, card = server
    page = browser_page
    _open_card_via_picker(page, base, card)
    page.locator(".card").first.click()
    page.locator(".card").nth(2).click(modifiers=["Shift"])
    page.wait_for_selector("#selectionCount:text-matches('3 selected')", timeout=10_000)
    page.keyboard.press("4")
    page.wait_for_function(
        """async () => {
          const tok = sessionStorage.getItem('shotsift-token');
          const sessions = await (await fetch('/api/sessions', {headers: {'X-Shotsift-Token': tok}})).json();
          const sid = sessions.sessions[0].id;
          const photos = (await (await fetch(`/api/sessions/${sid}/photos?limit=100`, {headers: {'X-Shotsift-Token': tok}})).json()).photos;
          return photos.filter(p => p.rating === 4).length >= 3;
        }""",
        timeout=15_000,
    )
    page.keyboard.press("Control+z")
    page.wait_for_function(
        """async () => {
          const tok = sessionStorage.getItem('shotsift-token');
          const sessions = await (await fetch('/api/sessions', {headers: {'X-Shotsift-Token': tok}})).json();
          const sid = sessions.sessions[0].id;
          const photos = (await (await fetch(`/api/sessions/${sid}/photos?limit=100`, {headers: {'X-Shotsift-Token': tok}})).json()).photos;
          return photos.filter(p => p.rating === 4).length === 0;
        }""",
        timeout=15_000,
    )


def test_sort_select_orders_grid(browser_page, server):
    base, card = server
    page = browser_page
    page.goto(f"{base}/?t={TOKEN}&folder={card.parent}")
    page.wait_for_selector(".card", timeout=60_000)
    page.select_option("#sortSelect", "keeper_asc")
    page.wait_for_timeout(1200)
    sorted_pids = page.evaluate(
        """async () => {
          const tok = sessionStorage.getItem('shotsift-token');
          const sessions = await (await fetch('/api/sessions', {headers: {'X-Shotsift-Token': tok}})).json();
          const sid = sessions.sessions[0].id;
          const photos = (await (await fetch(`/api/sessions/${sid}/photos?limit=100&sort=keeper_asc`, {headers: {'X-Shotsift-Token': tok}})).json()).photos;
          return photos.map(p => p.pid);
        }"""
    )
    assert page.locator(".card").first.get_attribute("data-pid") == sorted_pids[0]
    page.click("#sessionLabel")
    page.keyboard.press("ArrowRight")
    page.wait_for_selector(".card.focused", timeout=10_000)


def test_resume_restores_position_after_reload(browser_page, server):
    base, card = server
    page = browser_page
    page.goto(f"{base}/?t={TOKEN}&folder={card.parent}")
    page.wait_for_selector(".card", timeout=60_000)
    page.click("#sessionLabel")
    page.keyboard.press("ArrowRight")
    page.keyboard.press("ArrowRight")
    expected_pid = page.locator(".card.focused").get_attribute("data-pid")
    page.wait_for_timeout(1200)
    page.wait_for_function(
        """async (pid) => {
          const tok = sessionStorage.getItem('shotsift-token');
          const sessions = await (await fetch('/api/sessions', {headers: {'X-Shotsift-Token': tok}})).json();
          const state = await (await fetch(`/api/sessions/${sessions.sessions[0].id}`, {headers: {'X-Shotsift-Token': tok}})).json();
          return state.current_pid === pid;
        }""",
        arg=expected_pid,
        timeout=15_000,
    )
    page.reload()
    page.wait_for_selector(".card.focused", timeout=60_000)
    assert page.locator(".card.focused").get_attribute("data-pid") == expected_pid


def test_loupe_prefetch_and_export_estimate(browser_page, server):
    base, card = server
    page = browser_page
    previews = []
    page.on("request", lambda r: previews.append(r.url) if "/preview" in r.url else None)
    page.goto(f"{base}/?t={TOKEN}&folder={card.parent}")
    page.wait_for_selector(".card", timeout=60_000)
    page.keyboard.press("l")
    page.wait_for_selector("#loupeView:not([hidden])")
    page.wait_for_timeout(1500)
    distinct = {u.split("?")[0] for u in previews}
    assert len(distinct) >= 3  # current + prefetched neighbours (T33)
    page.keyboard.press("g")
    page.click("#exportBtn")
    page.wait_for_selector("#exportModal:not([hidden])")
    page.wait_for_selector("#exportEstimate:text-matches('Estimate:')", timeout=15_000)


def test_v31_loupe_filmstrip_is_windowed(browser_page, server):
    base, card = server
    page = browser_page
    big = card.parent.parent / "bigcard"
    if not big.exists():
        for i in range(2000):
            make_jpeg(big / f"IMG_{i:04d}.JPG", size=(64, 48))
    page.goto(f"{base}/?t={TOKEN}&folder={big}")
    page.wait_for_selector(".card", timeout=180_000)
    assert page.locator(".card").count() <= 300
    page.keyboard.press("l")
    page.wait_for_selector("#loupeView:not([hidden])")
    for _ in range(70):
        page.keyboard.press("ArrowRight")
    page.wait_for_timeout(300)
    count = page.locator("#filmstrip img").count()
    assert 0 < count <= 61  # V31: windowed around current, not one thumb per photo


def _browse_to(page, path: Path):
    page.click("#openFolderBtn")
    page.wait_for_selector("#browseModal:not([hidden])")
    page.evaluate(
        """(path) => {
          const input = document.getElementById('browsePathInput');
          input.value = path;
          input.dispatchEvent(new Event('change', {bubbles: true}));
        }""",
        str(path),
    )
    page.click("#browseOpenBtn")


def test_second_scan_hides_deck_chrome_first(browser_page, server):
    base, card = server
    page = browser_page
    _open_card_via_picker(page, base, card)
    assert page.evaluate("document.body.classList.contains('deck')")
    page.evaluate(
        """() => {
          window.__scanStates = [];
          const pw = document.getElementById('progressWrap');
          const toolbar = document.getElementById('toolbar');
          new MutationObserver(() => {
            if (!pw.hidden) {
              window.__scanStates.push({
                deck: document.body.classList.contains('deck'),
                toolbarHidden: toolbar.hidden,
              });
            }
          }).observe(document.body, {attributes: true, subtree: true, attributeFilter: ['class', 'hidden']});
        }"""
    )
    _browse_to(page, card.parent)
    page.wait_for_function("() => (window.__scanStates || []).length > 0", timeout=30_000)
    page.wait_for_function(
        "() => document.body.classList.contains('deck') && document.getElementById('progressWrap').hidden",
        timeout=60_000,
    )
    states = page.evaluate("window.__scanStates")
    assert states and all((not s["deck"]) and s["toolbarHidden"] for s in states)


def test_scan_error_restores_landing(browser_page, server):
    base, card = server
    page = browser_page
    page.goto(f"{base}/?t={TOKEN}")
    pattern = "**/api/sessions/*"
    page.route(
        pattern,
        lambda route: route.fulfill(
            status=200,
            content_type="application/json",
            body='{"status":"error","error":"boom","phase":"scan","done":0,"total":0}',
        ),
    )
    try:
        _browse_to(page, card.parent)
        # Wait for the error observable first: landing is visible before _browse_to's async work runs.
        page.wait_for_function(
            "() => document.getElementById('appError').textContent.includes('boom')",
            timeout=30_000,
        )
        assert page.locator("#landing").is_visible()
        assert not page.evaluate("document.body.classList.contains('deck')")
        assert page.locator("#toolbar").is_hidden()
    finally:
        page.unroute(pattern)


def test_t54_deck_geometry_stays_inside_desktop_and_narrow_viewports(browser_page, server):
    base, card = server
    page = browser_page
    try:
        page.set_viewport_size({"width": 1400, "height": 900})
        page.goto(f"{base}/?t={TOKEN}")
        for sel in ("#workspace", "#rail", "#inspector", "#filmstripDock"):
            assert page.locator(sel).is_hidden(), sel
        assert page.locator("#landing").is_visible()

        _open_card_via_picker(page, base, card)
        for sel in ("#workspace", "#rail", "#inspector", "#filmstripDock", "#canvas"):
            assert page.locator(sel).is_visible(), sel
        assert page.locator("#landing").is_hidden()
        desktop = page.evaluate(
            """() => Object.fromEntries(["canvas", "filmstripDock"].map((id) => {
                const box = document.getElementById(id).getBoundingClientRect();
                return [id, { bottom: box.bottom, height: box.height }];
            }))"""
        )
        assert desktop["canvas"]["height"] >= 400
        assert desktop["filmstripDock"]["bottom"] <= 901
        assert page.evaluate("document.documentElement.scrollHeight <= innerHeight + 1")

        page.set_viewport_size({"width": 390, "height": 844})
        _open_card_via_picker(page, base, card)
        narrow = page.evaluate(
            """() => Object.fromEntries(["topbar", "canvas", "filmstripDock"].map((id) => {
                const box = document.getElementById(id).getBoundingClientRect();
                return [id, { bottom: box.bottom, height: box.height }];
            }))"""
        )
        assert page.get_attribute("#railToggle", "aria-expanded") == "false"
        assert page.locator("#rail").is_hidden()
        assert page.locator("#inspector").is_visible()
        assert narrow["topbar"]["height"] <= 430
        assert narrow["canvas"]["height"] >= 170
        assert narrow["filmstripDock"]["bottom"] <= 845
        assert page.evaluate("document.documentElement.scrollHeight <= innerHeight + 1")
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")
    finally:
        page.set_viewport_size({"width": 1400, "height": 900})


@pytest.mark.parametrize("viewport", [(1400, 900), (390, 844)], ids=("desktop", "narrow"))
def test_t58_frequent_commands_complete_inside_ten_seconds(browser_page, server, viewport):
    """Decision-gate observation: the normal fixture needs no command palette."""
    base, card = server
    page = browser_page
    try:
        page.set_viewport_size({"width": viewport[0], "height": viewport[1]})
        _open_card_via_picker(page, base, card)

        started = time.monotonic()
        page.keyboard.press("1")
        page.wait_for_selector(".card.focused .stars:text-matches('★')", timeout=10_000)
        assert time.monotonic() - started < 10

        started = time.monotonic()
        page.locator("#viewLoupeBtn").click()
        page.wait_for_selector("#loupeView:not([hidden])", timeout=10_000)
        assert time.monotonic() - started < 10

        started = time.monotonic()
        page.locator("#helpBtn").click()
        page.wait_for_selector("#cheatSheet:not([hidden])", timeout=10_000)
        assert time.monotonic() - started < 10
        page.keyboard.press("Escape")
    finally:
        page.set_viewport_size({"width": 1400, "height": 900})


def test_inspector_filmstrip_and_roving_focus_follow_grid(browser_page, server):
    base, card = server
    page = browser_page
    _open_card_via_picker(page, base, card)

    def focused_name() -> str:
        return page.text_content(".card.focused .meta") or ""

    def strip_current() -> str:
        return page.get_attribute(".filmstripItem.current", "aria-label") or ""

    assert focused_name() in (page.text_content("#loupeMeta") or "")
    assert focused_name() in strip_current()
    assert page.locator(".card[tabindex='0']").count() == 1
    assert page.locator(".card:not(.focused)[tabindex='0']").count() == 0

    for _ in range(10):
        page.keyboard.press("ArrowLeft")
    page.wait_for_timeout(150)
    first_position = page.text_content("#positionLabel")

    for _ in range(3):
        page.keyboard.press("ArrowRight")
        page.wait_for_timeout(150)
        assert focused_name() in (page.text_content("#loupeMeta") or "")
        assert focused_name() in strip_current()
        assert page.locator(".card[tabindex='0']").count() == 1
        assert page.locator(".card:not(.focused)[tabindex='0']").count() == 0
    assert page.text_content("#positionLabel") != first_position

    # Compare highlight drives the same inspector and filmstrip
    page.keyboard.press("c")
    page.wait_for_selector("#compareView:not([hidden])")
    page.wait_for_timeout(150)
    assert (page.text_content("#loupeMeta") or "").split(" · ")[0] in (
        page.text_content(".compareFrame.highlight div") or ""
    )
    page.keyboard.press("ArrowRight")
    page.wait_for_timeout(150)
    assert (page.text_content("#loupeMeta") or "").split(" · ")[0] in (
        page.text_content(".compareFrame.highlight div") or ""
    )

    # Filmstrip navigation from Grid updates focus, inspector and roving tab stop
    page.keyboard.press("g")
    page.wait_for_selector("#gridScroll:not([hidden])")
    page.locator(".filmstripItem").first.click()
    page.wait_for_timeout(150)
    assert focused_name() in (page.text_content("#loupeMeta") or "")
    assert page.locator(".card[tabindex='0']").count() == 1


def test_t55_rails_collapse_accessibly_at_desktop_and_narrow(browser_page, server):
    base, card = server
    page = browser_page
    try:
        for width, height in ((1400, 900), (390, 844)):
            page.set_viewport_size({"width": width, "height": height})
            _open_card_via_picker(page, base, card)
            for toggle, rail, descendant in (
                ("#railToggle", "#rail", "#hintFilter"),
                ("#inspectorToggle", "#inspector", "#loupeMeta"),
            ):
                if width == 390 and rail == "#rail":
                    assert page.get_attribute(toggle, "aria-expanded") == "false"
                    assert page.locator(rail).is_hidden()
                    page.locator(toggle).focus()
                    page.keyboard.press("Enter")
                assert page.get_attribute(toggle, "aria-expanded") == "true"
                if rail == "#rail":
                    page.locator(descendant).focus()
                    page.evaluate("(id) => document.getElementById(id).click()", toggle[1:])
                else:
                    page.locator(toggle).focus()
                    page.keyboard.press("Space")
                assert page.get_attribute(toggle, "aria-expanded") == "false"
                assert page.locator(rail).is_hidden()
                assert page.evaluate("() => document.activeElement.id") == toggle[1:]
                page.locator(toggle).focus()
                page.keyboard.press("Enter")
                assert page.get_attribute(toggle, "aria-expanded") == "true"
                assert page.locator(rail).is_visible()
            assert page.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth") <= 1
    finally:
        page.set_viewport_size({"width": 1400, "height": 900})


def test_t56_lights_out_preserves_canvas_and_controls(browser_page, server):
    base, card = server
    page = browser_page
    _open_card_via_picker(page, base, card)
    page.keyboard.press("l")
    page.wait_for_selector("#loupeView:not([hidden])")
    assert not page.evaluate("document.body.classList.contains('lights-out')")
    page.locator("#lightsOutToggle").focus()
    page.keyboard.press("Space")
    assert page.get_attribute("#lightsOutToggle", "aria-pressed") == "true"
    assert page.locator("#loupeImg").is_visible()
    assert page.locator("#viewLoupeBtn").is_visible()
    assert page.locator("#appStatus").is_visible()
    page.keyboard.press("Enter")
    assert page.get_attribute("#lightsOutToggle", "aria-pressed") == "false"


def test_t57_metadata_overlay_follows_loupe_and_compare_focus(browser_page, server):
    base, card = server
    page = browser_page
    _open_card_via_picker(page, base, card)
    assert page.locator("#metadataOverlayToggle").is_disabled()
    assert page.locator("#metadataOverlay").is_hidden()
    page.keyboard.press("l")
    page.wait_for_selector("#loupeView:not([hidden])")
    assert page.locator("#metadataOverlayToggle").is_enabled()
    page.locator("#metadataOverlayToggle").focus()
    page.keyboard.press("Space")
    assert page.locator("#metadataOverlay").is_visible()
    before = page.text_content("#metadataOverlay")
    assert before == page.text_content("#loupeMeta")
    page.keyboard.press("ArrowRight")
    page.wait_for_function("(text) => document.getElementById('metadataOverlay').textContent !== text", arg=before)
    assert page.text_content("#metadataOverlay") == page.text_content("#loupeMeta")
    page.keyboard.press("c")
    page.wait_for_selector("#compareView:not([hidden])")
    assert page.text_content("#metadataOverlay") == page.text_content("#loupeMeta")
    page.keyboard.press("1")
    page.wait_for_function("() => document.getElementById('metadataOverlay').textContent.includes('rating ★')")
    page.keyboard.press("g")
    assert page.locator("#metadataOverlay").is_hidden()
    assert page.locator("#metadataOverlayToggle").is_disabled()


def test_safety_sheet_preflight_finish_then_restore(browser_page, server, tmp_path):
    base, _shared = server
    page = browser_page
    # Finish/Restore moves source files: use a throwaway card so runs never depend on
    # a previous run having restored the shared fixture.
    card = tmp_path / "100SAFETY"
    for i in range(5):
        make_jpeg(card / f"SAFE_{i:04d}.JPG", color=(60 + i * 20, 120, 160), texture=True)
    _open_card_via_picker(page, base, card)
    page.locator(".card").first.click()
    page.keyboard.press("x")
    page.wait_for_function("() => document.querySelectorAll('.card.rejected').length >= 1", timeout=15_000)
    page.keyboard.press("ArrowRight")
    page.keyboard.press("x")
    page.wait_for_function("() => document.querySelectorAll('.card.rejected').length >= 2", timeout=15_000)

    page.click("#finishBtn")
    page.wait_for_selector("#safetySheet:not([hidden])")
    body = page.text_content("#safetyBody") or ""
    assert "2 rejected photo(s)" in body
    assert "_rejected/" in body
    assert "Restore" in body

    page.click("#safetyConfirmBtn")
    page.wait_for_function(
        "() => document.getElementById('safetyStatus').textContent.includes('Finished: moved')",
        timeout=30_000,
    )
    assert page.locator("#safetyRestoreBtn").is_visible()

    page.click("#safetyRestoreBtn")
    page.wait_for_function(
        "() => document.getElementById('safetyTitle').textContent === 'Restore rejects'",
        timeout=10_000,
    )
    assert "photo(s)" in (page.text_content("#safetyBody") or "")

    page.click("#safetyConfirmBtn")
    page.wait_for_function(
        "() => document.getElementById('safetyStatus').textContent.includes('Restored')",
        timeout=30_000,
    )


def test_compare_frame_fits_short_desktop(browser_page, server):
    base, card = server
    page = browser_page
    try:
        page.set_viewport_size({"width": 1600, "height": 600})  # wide and short: frames outgrow the view
        _open_card_via_picker(page, base, card)
        page.locator(".card", has_text="IMG_0010").click()  # a two-frame pair, so frames are wide
        page.keyboard.press("c")
        page.wait_for_selector("#compareView:not([hidden]) .compareFrame.highlight img")
        assert page.evaluate(
            """() => {
              const view = document.getElementById('compareView').getBoundingClientRect();
              const frame = document.querySelector('.compareFrame.highlight');
              const r = frame.lastElementChild.getBoundingClientRect();
              // caption must be on screen, not merely inside an overflowing container
              return frame.lastElementChild.contains(document.elementFromPoint(r.left + r.width / 2, r.bottom - 2));
            }"""
        )
    finally:
        page.set_viewport_size({"width": 1400, "height": 900})
