"""Isolation checks for the separately hosted static visual demo."""

from __future__ import annotations

from html.parser import HTMLParser
from pathlib import Path


DEMO = Path(__file__).resolve().parents[2] / "demo"
INDEX = DEMO / "index.html"
STYLES = DEMO / "demo.css"


class _Markup(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.tags: list[str] = []
        self.attributes: list[tuple[str, str | None]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.tags.append(tag)
        self.attributes.extend(attrs)


def _markup() -> _Markup:
    parser = _Markup()
    parser.feed(INDEX.read_text(encoding="utf-8"))
    return parser


def test_visual_demo_is_visibly_and_semantically_non_functional():
    page = INDEX.read_text(encoding="utf-8")
    parser = _markup()

    assert "Visual demo — non-functional" in page
    assert "h1" in parser.tags
    assert "main" in parser.tags


def test_visual_demo_has_no_interactive_or_remote_surface():
    parser = _markup()

    assert not set(parser.tags) & {
        "a",
        "audio",
        "button",
        "form",
        "iframe",
        "img",
        "input",
        "picture",
        "script",
        "select",
        "source",
        "svg",
        "textarea",
        "video",
    }
    assert all(name not in {"src", "action", "method"} for name, _ in parser.attributes)
    assert [(name, value) for name, value in parser.attributes if name == "href"] == [
        ("href", "demo.css")
    ]


def test_visual_demo_has_no_local_app_or_data_references():
    demo_text = "\n".join(
        (INDEX.read_text(encoding="utf-8"), STYLES.read_text(encoding="utf-8"))
    ).lower()

    for forbidden in (
        "/api",
        "token",
        "upload",
        "analytics",
        "shotsift",
        "static/",
        "import",
        "url(",
        ".jpg",
        ".jpeg",
        ".png",
        ".webp",
        ".raw",
        ".cr2",
        ".cr3",
        ".nef",
        ".arw",
        "card",
        "picker",
    ):
        assert forbidden not in demo_text, forbidden
