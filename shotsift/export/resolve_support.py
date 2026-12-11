"""Resolve 21 RAW support table (SPEC T19, V10).

Source: Blackmagic Design DaVinci Resolve 21 New Features Guide / Photo page
documentation (verified 2026-12-09): CR3, NEF, RAF, RW2 and ProRAW open
natively; Sony ARW only on newer bodies (model list in the .toml, cited there).
Unknown body/format => unsupported (auto mode then also exports a TIFF).
"""

from __future__ import annotations

import tomllib
from pathlib import Path

_DATA = Path(__file__).parent / "data" / "resolve21_raw_support.toml"
_TABLE_CACHE: dict[str, dict] = {}


def load_table(path: str | Path | None = None) -> dict:
    p = Path(path) if path else _DATA
    key = str(p)
    if key not in _TABLE_CACHE:  # parsed once per process; callers only read it (V49)
        with p.open("rb") as fh:
            _TABLE_CACHE[key] = tomllib.load(fh)
    return _TABLE_CACHE[key]


def is_supported(make: str, model: str, ext: str, table: dict | None = None) -> bool:
    table = table if table is not None else load_table()
    ext = ext.lower().lstrip(".")
    formats = {str(f).lower() for f in table.get("native_formats", [])}
    if ext in formats:
        return True
    model_key = f"{make} {model}".strip().casefold()
    for entry in table.get("supported_models", []):
        needle = str(entry).casefold()
        if needle and needle in model_key:
            return True
    return False
