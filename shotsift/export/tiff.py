"""16-bit TIFF development for Resolve-unsupported RAWs (SPEC T19, V10).

Camera white balance, no auto-bright, Rec.709/sRGB primaries to match
Resolve's default timeline.
"""

from __future__ import annotations

from pathlib import Path


class TiffError(RuntimeError):
    pass


def make_tiff(raw_path: str | Path, dest: str | Path) -> Path:
    try:
        import rawpy
    except ImportError as exc:
        raise TiffError("rawpy is not installed; cannot develop TIFF") from exc
    dest = Path(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    try:
        with rawpy.imread(str(raw_path)) as raw:
            rgb = raw.postprocess(
                output_bps=16,
                no_auto_bright=True,
                use_camera_wb=True,
                output_color=rawpy.ColorSpace.sRGB,
            )
    except Exception as exc:  # noqa: BLE001
        raise TiffError(f"LibRaw could not develop {raw_path}: {exc}") from exc
    # Write a genuine 16-bit TIFF: Pillow cannot merge I;16 bands into RGB,
    # but OpenCV writes uint16 TIFFs (tag 258 = 16,16,16).
    import cv2
    import numpy as np

    arr = np.asarray(rgb)
    if arr.dtype == np.uint16 and arr.ndim == 3 and arr.shape[2] == 3:
        bgr = cv2.cvtColor(arr, cv2.COLOR_RGB2BGR)
        if cv2.imwrite(str(dest), bgr):
            return dest
        raise TiffError(f"failed to write TIFF {dest}")
    # Non-16-bit fallback (should not happen with output_bps=16): scale down.
    from PIL import Image

    Image.fromarray(arr.astype("uint8")).save(str(dest))
    return dest


def tiff_estimate_bytes(raw_path: str | Path) -> int:
    """Rough TIFF size estimate for the export panel (V10 UX)."""
    try:
        size = Path(raw_path).stat().st_size
    except OSError:
        return 100_000_000
    return max(size * 3, 70_000_000)
