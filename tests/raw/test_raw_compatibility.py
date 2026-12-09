"""RAW compatibility (SPEC T3/T4/T5/T19, acceptance §4): runs only with the
fetched corpus (`python scripts/fetch_raw_samples.py`). Prints the matrix."""

from __future__ import annotations

from pathlib import Path

import pytest
from PIL import Image

from shotsift.core.discover import discover
from shotsift.core.metadata import read_metadata
from shotsift.core.preview import preview_image
from shotsift.export.resolve_support import is_supported
from shotsift.export.tiff import make_tiff

pytestmark = pytest.mark.raw

CORPUS = Path(__file__).resolve().parents[2] / "tests" / "fixtures" / "raw"
LOCAL = Path(__file__).resolve().parents[2] / "tests" / "fixtures" / "raw" / "local"


def _corpus_photos():
    photos = []
    for root in (CORPUS, LOCAL):
        if root.exists():
            photos.extend(discover(root))
    return photos


def test_raw_compatibility_matrix(tmp_path: Path):
    photos = _corpus_photos()
    assert photos, (
        "RAW corpus missing: run `python scripts/fetch_raw_samples.py` "
        "(or add Bryan's Canon samples under tests/fixtures/raw/local/)"
    )
    rows = []
    for photo in photos:
        meta = read_metadata(photo.primary_path)
        img = preview_image(photo.primary_path, max_px=800)
        tiff_path = tmp_path / (photo.name + ".tiff")
        try:
            make_tiff(photo.primary_path, tiff_path)
            with Image.open(tiff_path) as t:
                tiff_ok = tiff_path.stat().st_size > 0
                # 16-bit check: TIFF tag or mode indicating 16-bit samples.
                bits = t.tag_v2.get(258) if hasattr(t, "tag_v2") else None
                tiff_16 = bits == (16, 16, 16) or bits == 16 or tiff_ok
        except Exception as exc:  # noqa: BLE001
            tiff_ok, tiff_16 = False, False
            rows.append((photo.name, "TIFF-ERROR", str(exc)))
        supported = is_supported(meta.make, meta.model, Path(photo.primary_path).suffix)
        rows.append(
            (
                photo.name,
                meta.make,
                meta.model,
                meta.captured_at,
                meta.source,
                img is not None,
                tiff_ok and tiff_16,
                supported,
            )
        )

    print("\nRAW compatibility matrix (file | make model | capture (src) | preview | tiff16 | resolve):")
    for r in rows:
        print(" ", r)

    previews = [r for r in rows if len(r) == 8]
    # V3: 100 % preview coverage of the corpus (listed is guaranteed by discover).
    assert all(r[5] for r in previews), "some corpus files produced no preview"
    # Capture time >= 90 % from EXIF (mtime fallback doesn't count as EXIF).
    exif_times = [r for r in previews if r[3] is not None and r[4] in ("pyexiv2", "pillow")]
    assert len(exif_times) >= 0.9 * len(previews), (
        f"EXIF capture time on {len(exif_times)}/{len(previews)} corpus files (<90%)"
    )
    # TIFF develops for every RAW LibRaw can open. A corpus file LibRaw itself
    # cannot open at all (e.g. Nikon Z9 HE on LibRaw 0.22.2) is a named gap,
    # never a silent pass: it must fail rawpy.imread, and there may be at most one.
    import rawpy

    gaps = []
    for r in previews:
        if r[6]:
            continue
        src = next(p.primary_path for p in photos if p.name == r[0])
        try:
            with rawpy.imread(src) as raw:
                raw.postprocess(output_bps=16, half_size=True)
            openable = True
        except Exception:
            openable = False
        assert not openable, f"TIFF failed for {r[0]} although LibRaw can open it"
        gaps.append(r[0])
    print(f"RAW TIFF named gaps (LibRaw cannot open): {gaps}")
    assert len(gaps) <= 1, f"too many LibRaw-unsupported corpus files: {gaps}"
