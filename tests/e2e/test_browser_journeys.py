"""End-to-end: a photographer's whole journey in a real browser against a real server."""
from __future__ import annotations

import re
import zipfile
from pathlib import Path

import pytest
from playwright.sync_api import Page, expect

from tests.e2e.conftest import E2E_TOKEN
from tests.helpers import write_burst, write_photo

pytestmark = pytest.mark.e2e


def _upload(page: Page, base: str, files: list[Path], name: str) -> None:
    page.goto(base + "/")
    page.get_by_label("Event name").fill(name)
    page.locator("#file-input").set_input_files([str(f) for f in files])
    expect(page.locator("#file-count")).to_have_text(re.compile(rf"{len(files)} photos? selected"))
    page.get_by_role("button", name="Upload and cull").click()


def card(page: Page, name: str):
    return page.locator("article.card").filter(has=page.locator(".card-name", has_text=name))


def test_cull_review_override_export_delete(page: Page, server: str, tmp_path: Path) -> None:
    photos = write_burst(tmp_path / "in")
    _upload(page, server, list(photos.values()), "Patrons Day")

    expect(page).to_have_url(re.compile(r"#/events/[0-9a-f]{32}$"))
    expect(page.locator("#job-status")).to_have_text("done")
    expect(page.get_by_role("heading", name="Patrons Day")).to_be_visible()
    expect(page.locator("section.burst")).to_have_count(2)
    expect(page.locator("article.card")).to_have_count(4)

    sharp = card(page, "burst_sharp.jpg")
    expect(sharp.locator(".badge", has_text="Best")).to_be_visible()
    expect(card(page, "burst_soft.jpg").locator(".badge", has_text="Best")).to_have_count(0)
    loaded = sharp.locator("img").evaluate("img => img.complete && img.naturalWidth > 0")
    assert loaded

    page.get_by_label("Picks only").check()
    picks = page.locator("article.card").count()
    assert 1 <= picks < 4
    page.get_by_label("Picks only").uncheck()
    expect(page.locator("article.card")).to_have_count(4)

    card(page, "burst_soft.jpg").get_by_role("button", name="Rate 5 stars").click()
    expect(card(page, "burst_soft.jpg").get_by_text("edited")).to_be_visible()
    page.reload()
    expect(card(page, "burst_soft.jpg").get_by_role("button", name="Rate 5 stars")).to_have_attribute(
        "aria-pressed", "true")

    with page.expect_download() as info:
        page.get_by_role("link", name="Download XMP sidecars").click()
    zpath = tmp_path / "export.zip"
    info.value.save_as(zpath)
    with zipfile.ZipFile(zpath) as zf:
        assert 'xmp:Rating="5"' in zf.read("burst_soft.jpg.xmp").decode()
        assert "summary.json" in zf.namelist()

    page.get_by_role("link", name="All events").click()
    expect(page.get_by_role("link", name=re.compile("Patrons Day"))).to_be_visible()
    page.get_by_role("link", name=re.compile("Patrons Day")).click()
    page.once("dialog", lambda d: d.accept())
    page.get_by_role("button", name="Delete event").click()
    expect(page).to_have_url(re.compile(r"#/$"))
    expect(page.get_by_role("link", name=re.compile("Patrons Day"))).to_have_count(0)

    assert page.console_errors == []  # type: ignore[attr-defined]


def test_bad_upload_shows_reason(page: Page, server: str, tmp_path: Path) -> None:
    fake = tmp_path / "fake.jpg"
    fake.write_bytes(b"definitely not a photo")
    _upload(page, server, [fake], "Bad batch")
    expect(page.locator("#upload-status")).to_contain_text("fake.jpg is not a readable image")
    expect(page.get_by_role("button", name="Upload and cull")).to_be_enabled()


def test_hostile_filename_is_rendered_as_text(page: Page, server: str, tmp_path: Path) -> None:
    hostile = write_photo(tmp_path / "<img src=x onerror=window.__xss=1>.jpg")
    _upload(page, server, [hostile], "<b>bold</b>")
    expect(page.locator("#job-status")).to_have_text("done")
    expect(page.get_by_role("heading", name="<b>bold</b>")).to_be_visible()
    expect(page.locator(".card-name")).to_have_text("<img src=x onerror=window.__xss=1>.jpg")
    assert page.evaluate("window.__xss") is None


def test_accessibility_basics(page: Page, server: str, tmp_path: Path) -> None:
    _upload(page, server, [write_photo(tmp_path / "a.jpg")], "A11y")
    expect(page.locator("#job-status")).to_have_text("done")
    problems = page.evaluate("""() => {
        const out = [];
        if (!document.documentElement.lang) out.push('html lang missing');
        for (const img of document.querySelectorAll('img')) if (!img.alt) out.push('img without alt');
        for (const b of document.querySelectorAll('button, a')) {
            if (b.offsetParent === null) continue;
            const name = (b.getAttribute('aria-label') || b.textContent || '').trim();
            if (!name) out.push('unnamed control ' + b.outerHTML.slice(0, 60));
        }
        for (const i of document.querySelectorAll('input:not([type=hidden])')) {
            const labelled = i.labels && i.labels.length || i.getAttribute('aria-label');
            if (!labelled) out.push('unlabelled input ' + i.id);
        }
        return out;
    }""")
    assert problems == []
    expect(page.get_by_role("button", name="Sign out")).to_be_hidden()  # open mode: nothing to sign out of
    page.goto(server + "/")
    page.keyboard.press("Tab")
    focused = page.evaluate("document.activeElement && document.activeElement.textContent.trim()")
    assert focused == "ShotSift"


def test_sign_in_flow(page: Page, auth_server: str) -> None:
    page.goto(auth_server + "/")
    expect(page.get_by_role("heading", name="Sign in")).to_be_visible()
    page.get_by_label("Access token").fill("wrong")
    page.get_by_role("button", name="Sign in").click()
    expect(page.locator("#signin-error")).to_have_text("Wrong access token.")
    page.get_by_label("Access token").fill(E2E_TOKEN)
    page.get_by_role("button", name="Sign in").click()
    expect(page.get_by_role("heading", name="New event")).to_be_visible()
    page.reload()
    expect(page.get_by_role("heading", name="New event")).to_be_visible()
    page.get_by_role("button", name="Sign out").click()
    expect(page.get_by_role("heading", name="Sign in")).to_be_visible()


def test_quick_cull_with_keyboard_reject_and_resolve_export(page: Page, server: str, tmp_path: Path) -> None:
    photos = write_burst(tmp_path / "in")
    _upload(page, server, list(photos.values()), "Quick Cull")
    expect(page.locator("#job-status")).to_have_text("done")

    soft = card(page, "burst_soft.jpg")
    soft.get_by_role("button", name="Reject burst_soft.jpg").click()
    expect(card(page, "burst_soft.jpg")).to_have_class(re.compile(r"\brejected\b"))

    lone = card(page, "lone.jpg")
    lone.focus()
    page.keyboard.press("5")
    expect(card(page, "lone.jpg").get_by_role("button", name="Rate 5 stars")).to_have_attribute(
        "aria-pressed", "true")
    expect(card(page, "lone.jpg")).to_be_focused()
    page.keyboard.press("x")
    expect(card(page, "lone.jpg")).to_have_class(re.compile(r"\brejected\b"))
    page.keyboard.press("ArrowLeft")
    expect(page.locator("article.card:focus")).to_have_count(1)
    expect(card(page, "lone.jpg")).not_to_be_focused()

    page.get_by_label("Export photos rated").select_option("3")
    expect(page.locator("#export-count")).to_contain_text("photo")
    with page.expect_download() as info:
        page.get_by_role("link", name="Download photos for DaVinci Resolve").click()
    zpath = tmp_path / "photos.zip"
    info.value.save_as(zpath)
    with zipfile.ZipFile(zpath) as zf:
        names = zf.namelist()
    assert "Quick Cull/resolve_metadata.csv" in names
    assert not any(n.endswith(("burst_soft.jpg", "lone.jpg")) for n in names)
    assert any(n.endswith("/burst_sharp.jpg") for n in names)
    assert page.console_errors == []  # type: ignore[attr-defined]
