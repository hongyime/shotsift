"""Static checks on the shipped index.html: unique ids and the deck landmarks."""

from __future__ import annotations

from html.parser import HTMLParser
from pathlib import Path

INDEX = Path(__file__).resolve().parents[2] / "shotsift" / "app" / "static" / "index.html"


class _Ids(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.ids: list[str] = []
        self.attributes: dict[str, dict[str, str | None]] = {}

    def handle_starttag(self, tag, attrs):
        self.ids.extend(value for key, value in attrs if key == "id")
        values = dict(attrs)
        if values.get("id"):
            self.attributes[values["id"]] = values


def _ids() -> list[str]:
    parser = _Ids()
    parser.feed(INDEX.read_text(encoding="utf-8"))
    return parser.ids


def _attributes() -> dict[str, dict[str, str | None]]:
    parser = _Ids()
    parser.feed(INDEX.read_text(encoding="utf-8"))
    return parser.attributes


def test_index_html_ids_are_unique():
    ids = _ids()
    duplicates = sorted({i for i in ids if ids.count(i) > 1})
    assert duplicates == []


def test_index_html_keeps_deck_and_stable_ids():
    ids = set(_ids())
    for required in (
        "landing", "workspace", "rail", "canvas", "inspector", "filmstrip",
        "historyBtn", "finishBtn", "restoreBtn", "safetySheet",
        "exportModal", "browseModal", "cheatSheet",
        "sessionLabel", "sortSelect", "hintFilter", "selectionCount",
    ):
        assert required in ids, required


def test_index_html_presentation_controls_have_accessible_wiring():
    attributes = _attributes()
    for control, panel in (("railToggle", "rail"), ("inspectorToggle", "inspector")):
        assert attributes[control]["aria-controls"] == panel
        assert attributes[control]["aria-expanded"] == "true"
    assert attributes["lightsOutToggle"]["aria-pressed"] == "false"
    assert attributes["metadataOverlayToggle"]["aria-controls"] == "metadataOverlay"
    assert attributes["metadataOverlayToggle"]["aria-pressed"] == "false"
    assert attributes["metadataOverlay"]["role"] == "region"
