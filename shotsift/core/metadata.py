"""Metadata: pyexiv2 (per-process) -> Pillow EXIF -> mtime/sequence (SPEC T3).

pyexiv2 is not thread-safe: one ImageMetadata reader per worker process.
Callers in worker processes each construct their own MetadataReader.
"""

from __future__ import annotations

import logging
import re
import threading
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

logger = logging.getLogger(__name__)

_SEQ_RE = re.compile(r"(\d+)\s*$")
_DT_FORMATS = ("%Y:%m:%d %H:%M:%S", "%Y-%m-%d %H:%M:%S", "%Y:%m:%d %H:%M:%S.%f")


@dataclass
class PhotoMeta:
    captured_at: datetime | None = None
    subsec: float = 0.0
    make: str = ""
    model: str = ""
    width: int = 0
    height: int = 0
    orientation: int = 1
    sequence: int | None = None
    source: str = "mtime"  # pyexiv2 | pillow | mtime

    @property
    def camera_key(self) -> str:
        return f"{self.make} {self.model}".strip()

    def to_dict(self) -> dict:
        return {
            "captured_at": self.captured_at.isoformat() if self.captured_at else None,
            "subsec": self.subsec,
            "make": self.make,
            "model": self.model,
            "width": self.width,
            "height": self.height,
            "orientation": self.orientation,
            "sequence": self.sequence,
            "source": self.source,
        }


def parse_sequence(name: str) -> int | None:
    stem = Path(name).stem
    m = _SEQ_RE.search(stem)
    return int(m.group(1)) if m else None


def _parse_dt(value: object) -> tuple[datetime | None, float]:
    if not value:
        return None, 0.0
    text = str(value).strip()
    subsec = 0.0
    if "." in text:
        head, _, frac = text.partition(".")
        digits = "".join(c for c in frac if c.isdigit())
        if digits:
            subsec = int(digits) / (10 ** len(digits))
        text = head
    for fmt in _DT_FORMATS:
        try:
            return datetime.strptime(text, fmt), subsec
        except ValueError:
            continue
    return None, subsec


def _mtime_dt(path: Path) -> datetime | None:
    try:
        return datetime.fromtimestamp(path.stat().st_mtime)
    except OSError:
        return None


class MetadataReader:
    """One per worker process/thread. Thread-local pyexiv2 usage."""

    def __init__(self) -> None:
        self._local = threading.local()

    def _pyexiv2_meta(self, path: Path) -> PhotoMeta | None:
        try:
            import pyexiv2
        except ImportError:
            return None
        try:
            with pyexiv2.Image(str(path)) as img:
                exif = img.read_exif() or {}
                xmp = {}
                try:
                    xmp = img.read_xmp() or {}
                except Exception:  # noqa: BLE001 - xmp optional
                    xmp = {}

            def pick(*keys: str) -> str:
                for k in keys:
                    for src in (exif, xmp):
                        if k in src and str(src[k]).strip():
                            return str(src[k]).strip()
                return ""

            captured, subsec = _parse_dt(
                pick(
                    "Exif.Photo.DateTimeOriginal",
                    "Exif.Image.DateTime",
                    "Xmp.exif.DateTimeOriginal",
                    "Xmp.tiff.DateTime",
                )
            )
            try:
                w, h = (
                    int(exif.get("Exif.Photo.PixelXDimension", 0) or 0),
                    int(exif.get("Exif.Photo.PixelYDimension", 0) or 0),
                )
            except (TypeError, ValueError):
                w = h = 0
            make = pick("Exif.Image.Make", "Xmp.tiff.Make")
            model = pick("Exif.Image.Model", "Xmp.tiff.Model")
            if captured is None and not (make or model):
                return None  # nothing identifying: let the Pillow rung try (V34)
            return PhotoMeta(
                captured_at=captured,
                subsec=subsec,
                make=make,
                model=model,
                width=w,
                height=h,
                orientation=int(exif.get("Exif.Image.Orientation", 1) or 1)
                if str(exif.get("Exif.Image.Orientation", "")).strip().isdigit()
                else 1,
                sequence=parse_sequence(path.name),
                source="pyexiv2",
            )
        except Exception as exc:  # noqa: BLE001 - any reader failure falls back
            logger.debug("pyexiv2 failed for %s: %s", path, exc)
            return None

    def _pillow_meta(self, path: Path) -> PhotoMeta | None:
        try:
            from PIL import Image
            from PIL.ExifTags import TAGS

            with Image.open(path) as img:
                w, h = img.size
                exif = img.getexif()
                tags: dict[str, object] = {}
                if exif:
                    tags = {TAGS.get(k, k): v for k, v in exif.items()}
                    try:
                        for k, v in exif.get_ifd(0x8769).items():
                            tags.setdefault(TAGS.get(k, k), v)
                    except Exception as exc:  # noqa: BLE001
                        logger.debug("EXIF IFD read failed for %s: %s", path, exc)
                captured, subsec = _parse_dt(tags.get("DateTimeOriginal") or tags.get("DateTime"))
                if captured is None and w:
                    return PhotoMeta(
                        width=w,
                        height=h,
                        sequence=parse_sequence(path.name),
                        make=str(tags.get("Make", "")),
                        model=str(tags.get("Model", "")),
                        orientation=int(tags.get("Orientation", 1) or 1),
                        source="pillow",
                    )
                return PhotoMeta(
                    captured_at=captured,
                    subsec=subsec,
                    width=w,
                    height=h,
                    make=str(tags.get("Make", "")),
                    model=str(tags.get("Model", "")),
                    orientation=int(tags.get("Orientation", 1) or 1),
                    sequence=parse_sequence(path.name),
                    source="pillow",
                )
        except Exception as exc:  # noqa: BLE001
            logger.debug("Pillow metadata failed for %s: %s", path, exc)
            return None

    def read(self, path: str | Path) -> PhotoMeta:
        p = Path(path)
        meta = self._pyexiv2_meta(p) or self._pillow_meta(p)
        if meta is not None and meta.captured_at is not None:
            return meta
        # Fill gaps from lower rungs (mtime/sequence always available).
        base = meta or PhotoMeta()
        if base.captured_at is None:
            base.captured_at = _mtime_dt(p)
            if meta is None:
                base.source = "mtime"
        if base.sequence is None:
            base.sequence = parse_sequence(p.name)
        return base


_default_reader = MetadataReader()


def read_metadata(path: str | Path) -> PhotoMeta:
    return _default_reader.read(path)
