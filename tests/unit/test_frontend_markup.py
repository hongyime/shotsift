"""Static checks on the shipped index.html: unique ids and the deck landmarks."""

from __future__ import annotations

from html.parser import HTMLParser
from pathlib import Path

INDEX = Path(__file__).resolve().parents[2] / "shotsift" / "app" / "static" / "index.html"


class _Ids(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.ids: list[str] = []

    def handle_starttag(self, tag, attrs):
        self.ids.extend(value for key, value in attrs if key == "id")


def _ids() -> list[str]:
    parser = _Ids()
    parser.feed(INDEX.read_text(encoding="utf-8"))
    return parser.ids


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
