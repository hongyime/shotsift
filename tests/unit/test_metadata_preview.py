"""T3: metadata fallback chain + T4 preview scanner/draft decode."""

import io
from datetime import datetime
from pathlib import Path

from PIL import Image

from shotsift.core.metadata import MetadataReader, parse_sequence, read_metadata
from shotsift.core.preview import largest_embedded_jpeg, preview_image, preview_jpeg_bytes
from tests.helpers import make_jpeg


def _jpeg_bytes(size=(200, 100)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", size, (10, 20, 30)).save(buf, "JPEG")
    return buf.getvalue()


def test_scanner_picks_largest_complete_jpeg():
    small, big = _jpeg_bytes((20, 10)), _jpeg_bytes((200, 100))
    blob = b"junk" + small + b"middle" + big + b"trailing"
    found = largest_embedded_jpeg(blob)
    assert found == big


def test_scanner_truncated_decoy():
    small = _jpeg_bytes((30, 30))
    blob = b"\xff\xd8\xff\xe0incomplete-decoy-without-eoi" + small
    assert largest_embedded_jpeg(blob) == small
    assert largest_embedded_jpeg(b"no jpeg here") is None


def test_preview_downscales_jpeg(tmp_path: Path):
    p = make_jpeg(tmp_path / "big.jpg", size=(3000, 2000))
    img = preview_image(p, max_px=800)
    assert img is not None and max(img.size) <= 800
    data = preview_jpeg_bytes(p, max_px=400)
    assert data and data[:2] == b"\xff\xd8"


def test_preview_raw_fallback_scans_embedded_jpeg(tmp_path: Path):
    # A fake .ARW body LibRaw can't open: scanner must still find the preview (V3 fallback).
    raw = tmp_path / "NEW_BODY.ARW"
    raw.write_bytes(b"\x00" * 64 + _jpeg_bytes((320, 240)) + b"\x00" * 16)
    img = preview_image(raw, max_px=500)
    assert img is not None and img.size == (320, 240)


def _jpeg_bytes_with_orientation(orientation: int, size=(320, 240)) -> bytes:
    buf = io.BytesIO()
    img = Image.new("RGB", size, (10, 20, 30))
    exif = img.getexif()
    exif[274] = orientation
    img.save(buf, "JPEG", exif=exif.tobytes())
    return buf.getvalue()


def test_v33_raw_embedded_preview_transposes_by_file_exif(tmp_path: Path):
    raw = tmp_path / "NEW_BODY.ARW"
    raw.write_bytes(b"\x00" * 32 + _jpeg_bytes_with_orientation(6) + b"\x00" * 16)
    img = preview_image(raw, max_px=500)
    assert img is not None and img.size == (240, 320)


def test_v33_raw_preview_transposes_by_explicit_orientation(tmp_path: Path):
    raw = tmp_path / "NEW_BODY.ARW"
    raw.write_bytes(b"\x00" * 32 + _jpeg_bytes((320, 240)) + b"\x00" * 16)
    assert preview_image(raw, max_px=500, orientation=6).size == (240, 320)
    assert preview_image(raw, max_px=500, orientation=1).size == (320, 240)


def test_v33_cache_key_includes_orientation(tmp_path: Path):
    from shotsift.library.cache import cache_key

    p = make_jpeg(tmp_path / "a.jpg")
    assert cache_key(p, 400, orientation=1) != cache_key(p, 400, orientation=6)


def test_preview_missing_file_returns_none(tmp_path: Path):
    assert preview_image(tmp_path / "nope.jpg") is None


def test_metadata_exif_and_sequence(tmp_path: Path):
    p = make_jpeg(tmp_path / "IMG_0042.JPG", captured=datetime(2026, 5, 1, 10, 30, 0))
    meta = read_metadata(p)
    assert meta.captured_at == datetime(2026, 5, 1, 10, 30)
    assert meta.make == "Canon" and meta.model == "EOS R5"
    assert meta.sequence == 42
    assert meta.source in ("pyexiv2", "pillow")


def test_metadata_mtime_fallback_when_exif_stripped(tmp_path: Path):
    p = make_jpeg(tmp_path / "IMG_0007.JPG")  # no EXIF at all
    meta = MetadataReader().read(p)
    assert meta.captured_at is not None  # mtime rung
    assert meta.sequence == 7


def test_v34_camera_kept_without_datetime(tmp_path: Path, monkeypatch):
    # Audit A11: pyexiv2 meta with make/model but no datetime was discarded;
    # Pillow cannot read a real RAW, so the camera identity was lost.
    from unittest.mock import MagicMock

    fake_img = MagicMock()
    fake_img.read_exif.return_value = {
        "Exif.Image.Make": "Canon",
        "Exif.Image.Model": "EOS R5",
        "Exif.Photo.PixelXDimension": "6000",
        "Exif.Photo.PixelYDimension": "4000",
    }
    fake_img.read_xmp.return_value = {}
    ctx = MagicMock()
    ctx.__enter__.return_value = fake_img
    ctx.__exit__.return_value = False
    monkeypatch.setitem(__import__("sys").modules, "pyexiv2", MagicMock(Image=lambda p: ctx))
    raw = tmp_path / "IMG_0001.CR3"
    raw.write_bytes(b"fake-raw-bytes")
    meta = MetadataReader().read(raw)
    assert meta.make == "Canon" and meta.model == "EOS R5"
    assert meta.captured_at is not None  # mtime rung fills it
    assert meta.source == "pyexiv2"


def test_parse_sequence():
    assert parse_sequence("IMG_0123.JPG") == 123
    assert parse_sequence("photo.jpg") is None
    assert parse_sequence("DSC_0001.CR3") == 1
