"""Synthetic photo factories shared by every test layer (no real photos needed)."""
from __future__ import annotations

import io
from datetime import datetime
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

EXIF_IFD = 0x8769
DATETIME_ORIGINAL = 0x9003
BODY_SERIAL = 0xA431


def photo_bytes(
    *,
    kind: str = "sharp",
    taken_at: datetime | None = None,
    serial: str | None = None,
    size: tuple[int, int] = (320, 240),
    seed: int = 0,
    fmt: str = "JPEG",
) -> bytes:
    """Build an image. kind: sharp (mid-tone noise), soft (blurred), dark (crushed blacks)."""
    width, height = size
    rng = np.random.default_rng(seed)
    pixels = rng.integers(60, 200, size=(height, width, 3), dtype=np.uint8)
    if kind == "soft":
        pixels = cv2.GaussianBlur(pixels, (31, 31), 0)
    elif kind == "dark":
        pixels = (pixels // 40).astype(np.uint8)
    elif kind != "sharp":
        raise ValueError(kind)
    image = Image.fromarray(pixels[:, :, ::-1].copy())
    exif = Image.Exif()
    if taken_at is not None:
        exif.get_ifd(EXIF_IFD)[DATETIME_ORIGINAL] = taken_at.strftime("%Y:%m:%d %H:%M:%S")
    if serial is not None:
        exif.get_ifd(EXIF_IFD)[BODY_SERIAL] = serial
    buf = io.BytesIO()
    if fmt == "JPEG":
        image.save(buf, fmt, quality=92, exif=exif.tobytes())
    else:
        image.save(buf, fmt)
    return buf.getvalue()


def write_photo(path: Path, **kwargs) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(photo_bytes(**kwargs))
    return path


BURST_START = datetime(2026, 11, 20, 19, 30, 0)


def write_burst(directory: Path) -> dict[str, Path]:
    """Three frames 1 s apart (one burst) plus a lone frame a minute later."""
    from datetime import timedelta

    return {
        "sharp": write_photo(directory / "burst_sharp.jpg", kind="sharp", taken_at=BURST_START, seed=1),
        "soft": write_photo(directory / "burst_soft.jpg", kind="soft",
                            taken_at=BURST_START + timedelta(seconds=1), seed=2),
        "dark": write_photo(directory / "burst_dark.jpg", kind="dark",
                            taken_at=BURST_START + timedelta(seconds=2), seed=3),
        "lone": write_photo(directory / "lone.jpg", kind="sharp",
                            taken_at=BURST_START + timedelta(minutes=1), seed=4),
    }
