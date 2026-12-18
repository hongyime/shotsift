"""Folder discovery + RAW/JPEG pairing into Photo records (SPEC T2, V2/V3)."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from .formats import IMAGE_EXTS, kind_for_ext


@dataclass
class Photo:
    pid: str  # stable id within a session: relative path of the primary file
    folder: str  # absolute source folder (real path string)
    raw_path: str | None = None
    jpeg_path: str | None = None
    other_path: str | None = None  # png/tiff/webp singleton
    name: str = ""  # display stem name

    @property
    def primary_path(self) -> str:
        return self.raw_path or self.jpeg_path or self.other_path or ""

    @property
    def paths(self) -> list[str]:
        return [p for p in (self.raw_path, self.jpeg_path, self.other_path) if p]

    @property
    def kind(self) -> str:
        if self.raw_path and self.jpeg_path:
            return "RAW+JPG"
        if self.raw_path:
            return "RAW"
        if self.jpeg_path:
            return "JPG"
        return "IMG"

    def to_dict(self) -> dict:
        return {
            "pid": self.pid,
            "folder": self.folder,
            "name": self.name,
            "kind": self.kind,
            "raw_path": self.raw_path,
            "jpeg_path": self.jpeg_path,
            "other_path": self.other_path,
            "primary_path": self.primary_path,
        }


def discover(folder: str | Path) -> list[Photo]:
    """Recursively find known images under folder; skip _rejected/hidden. Pair by stem (V2)."""
    root = Path(folder)
    found: list[Path] = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d.casefold() != "_rejected" and not d.startswith("."))
        for name in sorted(filenames):
            if name.startswith("."):
                continue
            if Path(name).suffix.lower() in IMAGE_EXTS:
                found.append(Path(dirpath) / name)
    groups: dict[tuple[str, str], Photo] = {}
    order: list[Photo] = []
    used_pids: set[str] = set()

    def _pid_for(path: Path) -> str:
        # V28: stem-based pid stays stable when a pair loses its RAW or JPG half.
        rel = path.relative_to(root) if path.is_relative_to(root) else Path(path.name)
        base = rel.with_suffix("").as_posix()  # pid is '/' separated on every OS
        pid, n = base, 2
        while pid in used_pids:
            pid = f"{base}#{n}"
            n += 1
        used_pids.add(pid)
        return pid

    for path in found:
        key = (str(path.parent), path.stem.casefold())
        photo = groups.get(key)
        if photo is None:
            photo = Photo(
                pid=_pid_for(path),
                folder=str(root),
                name=path.stem,
            )
            groups[key] = photo
            order.append(photo)
        kind = kind_for_ext(path.suffix)
        slot = {"raw": "raw_path", "jpeg": "jpeg_path"}.get(kind or "", "other_path")
        if getattr(photo, slot) is None:
            setattr(photo, slot, str(path))
        else:  # second file of same kind+stem: keep as its own photo (V3 never drop)
            extra = Photo(pid=_pid_for(path), folder=str(root), name=path.stem)
            setattr(extra, slot, str(path))
            order.append(extra)
    return order
