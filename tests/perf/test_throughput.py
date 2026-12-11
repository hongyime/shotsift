"""Perf budget (SPEC V13): real-size 24 MP fixtures.

Generating 2,000 real 24 MP JPEGs in a test is impractical, so the budget is
checked by extrapolation: per-photo scoring time x 2000 <= 300 s, and first
thumbnail derivatives for the first screen <= 5 s. T23 records a fuller run.
"""

from __future__ import annotations

import time
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from shotsift.core.discover import discover
from shotsift.core.pipeline import score_photos
from shotsift.core.preview import preview_jpeg_bytes

pytestmark = pytest.mark.perf

N = 120  # sample of real-size frames; budget extrapolated to 2,000 (startup amortised)


def _make_24mp(path: Path, seed: int) -> None:
    """Photo-like 24 MP JPEG: gradients/shapes/grain (real entropy), not pure noise.

    Pure random noise is a worst-case entropy load no camera produces; this
    fixture approximates a real photograph's compressibility and decode cost.
    """
    rng = np.random.default_rng(seed)
    w, h = 750, 500  # 1/8 scale, upscaled 8x like a finished render
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    img = np.stack(
        [
            90 + 120 * (yy / h) + rng.normal(0, 6, (h, w)),
            110 + 80 * np.sin(xx / 90.0 + seed) + rng.normal(0, 6, (h, w)),
            140 - 90 * (xx / w) + rng.normal(0, 6, (h, w)),
        ],
        axis=2,
    )
    for _ in range(60):  # shapes/texture blobs
        cy, cx = rng.integers(0, h), rng.integers(0, w)
        r = int(rng.integers(4, 40))
        img[max(0, cy - r) : cy + r, max(0, cx - r) : cx + r] += rng.normal(30, 18)
    img = np.clip(img, 0, 255).astype(np.uint8)
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(img).resize((6000, 4000), Image.LANCZOS).save(path, "JPEG", quality=88)


@pytest.mark.parametrize("run", [0])
def test_v13_budget_extrapolated(run, tmp_path: Path):
    folder = tmp_path / "perf"
    for i in range(N):
        _make_24mp(folder / f"IMG_{i:04d}.JPG", seed=i)

    # First thumbnails: first screen (10) derivatives in <= 5 s (G1/V13a).
    photos = discover(folder)
    t0 = time.time()
    for photo in photos[:10]:
        assert preview_jpeg_bytes(photo.primary_path, max_px=400)
    thumb_seconds = time.time() - t0
    assert thumb_seconds <= 5.0, f"first thumbnails took {thumb_seconds:.2f}s"

    # Scoring per-photo extrapolation (G2/V13b) in the shipped configuration:
    # ProcessPool with (cores - 1) workers (SPEC T6), sequential as fallback.
    t0 = time.time()
    result = score_photos(photos)  # defaults: pool, workers=cpu-1
    elapsed = time.time() - t0
    assert result.summary()["scored_count"] == N
    per_photo = elapsed / N
    print(
        f"[perf] {N} x 24MP scored in {elapsed:.2f}s -> {per_photo:.3f}s/photo; "
        f"2000 extrapolated {per_photo * 2000:.0f}s (budget 300s); thumbs10 {thumb_seconds:.2f}s"
    )
    assert per_photo * 2000 <= 300, f"extrapolated 2000-photo score {per_photo * 2000:.0f}s > 300s"
