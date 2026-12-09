"""Neutralise untrusted upload filenames."""

from __future__ import annotations

import re
import unicodedata

_UNSAFE = re.compile(r"[^A-Za-z0-9._-]")
MAX_NAME = 120


def _basename(raw: str) -> str:
    return re.split(r"[\\/]", raw or "")[-1]


def display_name(raw: str) -> str:
    """Readable basename for display and export: no directories, no control chars."""
    name = "".join(ch for ch in _basename(raw) if unicodedata.category(ch)[0] != "C").strip()
    name = name[:200]
    if not name or set(name) == {"."}:
        return "file"
    return name


def safe_filename(raw: str) -> str:
    """ASCII-only basename that is safe to use as a path component on any OS."""
    name = _UNSAFE.sub("_", _basename(raw)).lstrip(".")
    if not name.strip("._"):
        return "file"
    if len(name) > MAX_NAME:
        stem, dot, ext = name.rpartition(".")
        if dot and 0 < len(ext) <= 10:
            name = stem[: MAX_NAME - len(ext) - 1] + "." + ext
        else:
            name = name[:MAX_NAME]
    return name
