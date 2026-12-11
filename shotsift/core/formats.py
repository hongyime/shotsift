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

