"""Health + folder browser (SPEC C2, T9): removable drives first."""

from __future__ import annotations

import os
import sys
from pathlib import Path

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

router = APIRouter()


def _roots() -> list[str]:
    roots: list[str] = []
    if sys.platform == "win32":
        import string

        for letter in string.ascii_uppercase:
            p = f"{letter}:\\"
            if Path(p).exists():
                roots.append(p)
    else:
        user = os.environ.get("USER", "")
        for cand in (f"/media/{user}", f"/run/media/{user}", str(Path.home())):
            if cand and Path(cand).is_dir() and cand not in roots:
                roots.append(cand)
    return roots


@router.get("/api/health")
def health(request: Request):
    return {"status": "ok", "version": "0.3.0"}


@router.get("/api/browse")
def browse(request: Request, path: str = ""):
    roots = _roots()
    target = Path(path).expanduser() if path else (Path(roots[0]) if roots else Path.home())
    if not target.exists():
        return JSONResponse({"error": f"path does not exist: {target}"}, status_code=404)
    if target.is_file():
        target = target.parent
    entries = []
    try:
        children = sorted(target.iterdir(), key=lambda p: (not p.is_dir(), p.name.casefold()))
    except PermissionError:
        return JSONResponse({"error": f"cannot read folder: {target}"}, status_code=403)
    for child in children:
        if child.name.startswith("."):
            continue
        entries.append({"name": child.name, "path": str(child), "is_dir": child.is_dir()})
    parent = str(target.parent) if str(target.parent) != str(target) else None
    return {"path": str(target), "parent": parent, "roots": roots, "entries": entries}
