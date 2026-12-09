"""Photo factories for tests: real JPEGs with/without EXIF, fake RAW pairs."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from PIL import Image


def make_jpeg(
    path: Path,
    color=(120, 140, 160),
    size=(640, 480),
    captured: datetime | None = None,
    make: str = "Canon",
    model: str = "EOS R5",
    texture: bool = False,
) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    img = Image.new("RGB", size, color)
    if texture:
        px = img.load()
        step = 37
        for y in range(0, size[1], step):
            for x in range(0, size[0], step):
                px[x if x < size[0] else size[0] - 1, y if y < size[1] else size[1] - 1] = (
                    (x * 7) % 255,
                    (y * 3) % 255,
                    ((x + y) * 5) % 255,
                )
    exif = Image.Exif()
    if captured is not None:
        exif[306] = captured.strftime("%Y:%m:%d %H:%M:%S")  # DateTime
        exif[36867] = captured.strftime("%Y:%m:%d %H:%M:%S")  # DateTimeOriginal
        exif[271] = make  # Make (315 would be Artist)
        exif[272] = model
    img.save(path, "JPEG", quality=88, exif=exif.tobytes() if captured is not None else b"")
    return path


def write_pair(
    folder: Path, stem: str, jpeg_kwargs: dict | None = None, raw_bytes: bytes = b"faux-raw"
) -> tuple[Path, Path]:
    """A .CR3 + .JPG pair with the same stem (V2)."""
    folder.mkdir(parents=True, exist_ok=True)
    jpg = make_jpeg(folder / f"{stem}.JPG", **(jpeg_kwargs or {}))
    raw = folder / f"{stem}.CR3"
    raw.write_bytes(raw_bytes)
    return raw, jpg


def sha256_listing(folder: Path) -> dict[str, str]:
    import hashlib

    out: dict[str, str] = {}
    for p in sorted(folder.rglob("*")):
        if p.is_file():
            out[str(p.relative_to(folder))] = hashlib.sha256(p.read_bytes()).hexdigest()
    return out
