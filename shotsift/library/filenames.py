"""Neutralise untrusted upload filenames."""

from __future__ import annotations

import re
import unicodedata
from pathlib import Path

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


def unique_path(dest: Path, taken: set[Path] | None = None) -> Path:
    """First free variant of dest (`name-2.ext`, …), optionally reserving in `taken`."""
    if (taken is None or dest not in taken) and not dest.exists():
        if taken is not None:
            taken.add(dest)
        return dest
    n = 2
    while True:
        cand = dest.with_name(f"{dest.stem}-{n}{dest.suffix}")
        if (taken is None or cand not in taken) and not cand.exists():
            if taken is not None:
                taken.add(cand)
            return cand
        n += 1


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
