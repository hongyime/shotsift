"""Image/RAW format tables and photo-kind classification (SPEC C2/T2)."""

from __future__ import annotations

RAW_EXTS = {".cr2", ".cr3", ".nef", ".arw", ".raf", ".rw2", ".orf", ".dng", ".pef", ".srw", ".mrw"}
JPEG_EXTS = {".jpg", ".jpeg"}
IMAGE_EXTS = RAW_EXTS | JPEG_EXTS | {".png", ".tif", ".tiff", ".webp"}


def kind_for_ext(ext: str) -> str | None:
    """'raw' | 'jpeg' | 'image' for a suffix like '.CR3', else None."""
    e = ext.lower()
    if e in RAW_EXTS:
        return "raw"
    if e in JPEG_EXTS:
        return "jpeg"
    if e in IMAGE_EXTS:
        return "image"
    return None


def is_known_image(name: str) -> bool:
    return "." in name and kind_for_ext("." + name.rsplit(".", 1)[-1]) is not None


def pair_key(path_name: str) -> tuple[str, str]:
    """(directory, casefolded stem) — RAW+JPEG with same key are one photo (V2)."""
    from pathlib import PurePosixPath, PureWindowsPath

    p = PureWindowsPath(path_name) if "\\" in path_name else PurePosixPath(path_name)
    parent = str(p.parent)
    if "\\" in path_name:  # Windows paths are case-insensitive (V11)
        parent = parent.casefold()
    stem = p.stem.casefold()
    return (parent, stem)
