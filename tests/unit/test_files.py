"""S4.3 — untrusted upload names never escape the job directory or the zip."""
from __future__ import annotations

import pytest

from src.web.files import display_name, safe_filename


@pytest.mark.parametrize(("raw", "expected"), [
    ("../../etc/passwd.jpg", "passwd.jpg"),
    ("C:\\Users\\x\\IMG 01.JPG", "IMG_01.JPG"),
    ("<script>.jpg", "_script_.jpg"),
    (".hidden.jpg", "hidden.jpg"),
    ("café.jpg", "caf_.jpg"),
    ("", "file"),
    ("..", "file"),
])
def test_safe_filename(raw: str, expected: str) -> None:
    assert safe_filename(raw) == expected


def test_safe_filename_truncates_but_keeps_extension() -> None:
    name = safe_filename("a" * 300 + ".jpeg")
    assert len(name) <= 120
    assert name.endswith(".jpeg")


@pytest.mark.parametrize(("raw", "expected"), [
    ("../../etc/passwd.jpg", "passwd.jpg"),
    ("C:\\Users\\x\\IMG 01.JPG", "IMG 01.JPG"),
    ("café\x00\x1f.jpg", "café.jpg"),
    ("", "file"),
    ("..", "file"),
])
def test_display_name_keeps_readable_basename(raw: str, expected: str) -> None:
    assert display_name(raw) == expected
