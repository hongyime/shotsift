"""Preview extraction: JPEG draft decode, rawpy thumb, embedded-JPEG scan (SPEC T4, V3)."""

from __future__ import annotations

import io
import logging
from pathlib import Path

logger = logging.getLogger(__name__)

_SOI = b"\xff\xd8\xff"
_EOI = b"\xff\xd9"


def _jpeg_candidate_end(data: bytes, start: int) -> int | None:
    """Walk JPEG markers from SOI at `start`; return EOI end index or None.

    Rejects decoy SOI bytes whose segment lengths don't parse — unlike a
    naive SOI..EOI slice, a decoy cannot swallow the real preview after it.
    """
    n = len(data)
    pos = start + 2
    while pos + 4 <= n:
        if data[pos] != 0xFF:
            return None
        marker = data[pos + 1]
        if marker == 0xD9:  # EOI
            return pos + 2
        if marker == 0xDA:  # SOS: entropy-coded data follows the header
            seg_len = int.from_bytes(data[pos + 2 : pos + 4], "big")
            if seg_len < 2:
                return None
            i = pos + 2 + seg_len
            while i + 1 < n:
                if data[i] != 0xFF:
                    i += 1
                    continue
                nxt = data[i + 1]
                if nxt == 0x00 or 0xD0 <= nxt <= 0xD7:  # stuffed byte / restart
                    i += 2
                    continue
                if nxt == 0xD9:
                    return i + 2
                return None
            return None
        if marker == 0x01 or 0xD0 <= marker <= 0xD7:  # standalone markers
            pos += 2
            continue
        seg_len = int.from_bytes(data[pos + 2 : pos + 4], "big")
        if seg_len < 2:
            return None
        pos += 2 + seg_len
    return None


def largest_embedded_jpeg(data: bytes) -> bytes | None:
    """Largest structurally-valid, decodable JPEG inside data, or None."""
    candidates: list[bytes] = []
    start = 0
    while True:
        i = data.find(_SOI, start)
        if i < 0:
            break
        end = _jpeg_candidate_end(data, i)
        if end is not None:
            candidates.append(data[i:end])
            start = end
        else:
            start = i + 3
    if not candidates:
        return None
    candidates.sort(key=len, reverse=True)
    try:
        from PIL import Image

        for cand in candidates[:10]:
            try:
                with Image.open(io.BytesIO(cand)) as img:
                    img.load()
                return cand
            except Exception as exc:  # noqa: BLE001 - try next candidate
                logger.debug("embedded JPEG candidate rejected: %s", exc)
    except ImportError:
        pass
    return candidates[0]


def _apply_orientation(img, orientation: int | None):
    """Transpose by explicit EXIF orientation value, or the image's own EXIF when None (V33)."""
    from PIL import Image as PILImage
    from PIL import ImageOps

    try:
        if orientation is None:
            return ImageOps.exif_transpose(img)
        transpose = PILImage.Transpose
        method = {
            2: transpose.FLIP_LEFT_RIGHT,
            3: transpose.ROTATE_180,
            4: transpose.FLIP_TOP_BOTTOM,
            5: transpose.TRANSPOSE,
            6: transpose.ROTATE_270,
            7: transpose.TRANSVERSE,
            8: transpose.ROTATE_90,
        }.get(int(orientation))
        return img.transpose(method) if method is not None else img
    except Exception:  # noqa: BLE001
        return img


def _decode_jpeg_bytes(data: bytes, max_px: int, orientation: int | None = None):
    from PIL import Image

    img = Image.open(io.BytesIO(data))
    img.draft("RGB", (max_px, max_px))
    img.load()
    if img.mode != "RGB":
        img = img.convert("RGB")
    if max(img.size) > max_px:
        img.thumbnail((max_px, max_px))
    return _apply_orientation(img, orientation)


def preview_image(path: str | Path, max_px: int = 2048, orientation: int | None = None):
    """Return a PIL Image preview (<=max_px longest edge), or None (V3: caller shows placeholder)."""
    p = Path(path)
    suffix = p.suffix.lower()
    # JPEG / other decodable stills: draft decode straight from file.
    from .formats import RAW_EXTS

    if suffix not in RAW_EXTS:
        try:
            from PIL import Image

            img = Image.open(p)
            img.draft("RGB", (max_px, max_px))
            img.load()
            if img.mode != "RGB":
                img = img.convert("RGB")
            if max(img.size) > max_px:
                img.thumbnail((max_px, max_px))
            return _apply_orientation(img, orientation)
        except Exception as exc:  # noqa: BLE001
            logger.debug("preview decode failed for %s: %s", p, exc)
            return None
    # RAW: rawpy embedded thumb first.
    thumb = raw_thumb_bytes(p)
    if thumb:
        try:
            return _decode_jpeg_bytes(thumb, max_px, orientation)
        except Exception as exc:  # noqa: BLE001
            logger.debug("raw thumb decode failed for %s: %s", p, exc)
    # Fallback: scan raw bytes for largest embedded JPEG (new bodies LibRaw doesn't know).
    try:
        blob = largest_embedded_jpeg(p.read_bytes())
        if blob:
            return _decode_jpeg_bytes(blob, max_px, orientation)
    except Exception as exc:  # noqa: BLE001
        logger.debug("embedded JPEG scan failed for %s: %s", p, exc)
    # Last resort (e.g. lossless DNGs with no embedded JPEG): develop at half size.
    return _develop_preview(p, max_px, orientation)


def raw_thumb_bytes(path: str | Path) -> bytes | None:
    try:
        import rawpy
    except ImportError:
        return None
    try:
        with rawpy.imread(str(path)) as raw:
            thumb = raw.extract_thumb()
            data = thumb.data
            if thumb.format == rawpy.ThumbFormat.JPEG:
                return data
            # Bitmap thumbs: re-encode via PIL if possible.
            from PIL import Image

            img = Image.fromarray(data)
            buf = io.BytesIO()
            img.save(buf, "JPEG", quality=88)
            return buf.getvalue()
    except Exception as exc:  # noqa: BLE001
        logger.debug("rawpy thumb failed for %s: %s", path, exc)
        return None


def _develop_preview(path: Path, max_px: int, orientation: int | None = None):
    try:
        import rawpy
        from PIL import Image

        with rawpy.imread(str(path)) as raw:
            arr = raw.postprocess(half_size=True)
        img = Image.fromarray(arr)
        if max(img.size) > max_px:
            img.thumbnail((max_px, max_px))
        return _apply_orientation(img, orientation)
    except Exception as exc:  # noqa: BLE001
        logger.debug("half-size develop failed for %s: %s", path, exc)
        return None


def preview_jpeg_bytes(
    path: str | Path, max_px: int = 2048, quality: int = 82, orientation: int | None = None
) -> bytes | None:
    img = preview_image(path, max_px=max_px, orientation=orientation)
    if img is None:
        return None
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=quality, optimize=True)
    return buf.getvalue()
