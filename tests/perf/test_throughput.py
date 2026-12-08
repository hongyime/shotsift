"""Performance budget: a realistic burst-heavy batch must cull fast on laptop CPU."""
from __future__ import annotations

import time
from datetime import timedelta
from pathlib import Path

import pytest

from src.pipeline import score_paths
from tests.helpers import BURST_START, write_photo

pytestmark = pytest.mark.perf

FRAMES = 24
BUDGET_SECONDS_PER_FRAME = 0.75  # generous for CI runners; L390 measured ~0.16 s/frame (2026-12-06)


def test_1080p_batch_within_budget(tmp_path: Path) -> None:
    paths = [
        str(write_photo(tmp_path / f"f{i:02d}.jpg", kind="sharp" if i % 3 else "soft",
                        taken_at=BURST_START + timedelta(seconds=i * 2 if i % 4 else i * 10),
                        size=(1920, 1080), seed=i))
        for i in range(FRAMES)
    ]
    start = time.perf_counter()
    result = score_paths(paths)
    elapsed = time.perf_counter() - start
    print(f"\n{FRAMES} frames in {elapsed:.2f}s ({elapsed / FRAMES * 1000:.0f} ms/frame)")
    assert len(result.scored) == FRAMES
    assert elapsed < FRAMES * BUDGET_SECONDS_PER_FRAME
