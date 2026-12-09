"""T6/T7: vision scoring at <=1280px, burst time grouping + dHash/sequence fallback."""

from datetime import datetime, timedelta

import numpy as np

from shotsift.core.discover import Photo
from shotsift.core.metadata import PhotoMeta
from shotsift.core.scoring import (
    ScoredPhoto,
    compute_dhash_from_gray,
    group_bursts,
    hamming,
    score_keeper,
    suggest,
)
from shotsift.core.vision import laplacian_focus, resize_quality_image


def _photo(pid: str) -> Photo:
    return Photo(pid=pid, folder="/x", jpeg_path=f"/x/{pid}.jpg", name=pid)


def _scored(pid: str, meta: PhotoMeta, dhash: int = 0, focus: float = 100.0) -> ScoredPhoto:
    return ScoredPhoto(photo=_photo(pid), meta=meta, focus_score=focus, dhash=dhash)


def test_vision_caps_at_1280():
    big = np.zeros((4000, 6000), dtype=np.uint8)
    assert resize_quality_image(big).shape == (853, 1280)


def test_focus_sharp_beats_blurred():
    rng = np.random.default_rng(7)
    sharp = rng.integers(0, 255, (400, 600), dtype=np.uint8)
    import cv2

    blurred = cv2.GaussianBlur(sharp, (21, 21), 0)
    assert laplacian_focus(sharp) > laplacian_focus(blurred) * 5


def test_time_burst_grouping():
    t0 = datetime(2026, 5, 1, 10, 0, 0)

    def meta(s):
        return PhotoMeta(captured_at=t0 + timedelta(seconds=s), source="pillow", make="Canon", model="R5")

    frames = [_scored("a", meta(0)), _scored("b", meta(1)), _scored("c", meta(2)), _scored("d", meta(60))]
    bursts = group_bursts(frames)
    assert sorted(len(b) for b in bursts) == [1, 3]


def test_fallback_grouping_sequence_and_dhash():
    # No EXIF capture time (mtime source): adjacent sequences + similar dHash group.
    def m(seq):
        return PhotoMeta(
            captured_at=datetime(2026, 5, 1, 10, 0, 0), source="mtime", sequence=seq, make="", model=""
        )

    h1 = 0xAAAAAAAAAAAAAAAA
    h2 = h1 ^ 0b101  # distance 2: similar
    h3 = 0x5555555555555555  # far
    frames = [
        _scored("s1", m(1), h1),
        _scored("s2", m(2), h2),
        _scored("s3", m(3), h3),
        _scored("s4", m(50), h1),
    ]
    bursts = group_bursts(frames)
    groups = [sorted(s.pid for s in b) for b in bursts]
    assert ["s1", "s2"] in groups
    assert ["s3"] in groups and ["s4"] in groups


def test_dhash_similar_images_close():

    g1 = np.tile(np.arange(200, dtype=np.uint8), (100, 1))
    g2 = g1.copy()
    g2[::2] = 255 - g2[::2]
    far = np.tile(np.arange(200, dtype=np.uint8)[::-1].copy(), (100, 1))
    assert hamming(compute_dhash_from_gray(g1), compute_dhash_from_gray(g2)) < 64
    assert hamming(compute_dhash_from_gray(g1), compute_dhash_from_gray(far)) > hamming(
        compute_dhash_from_gray(g1), compute_dhash_from_gray(g2)
    )


def test_suggest_marks_best_never_rates():
    t0 = datetime(2026, 5, 1, 10, 0, 0)
    meta = PhotoMeta(captured_at=t0, source="pillow")
    a = _scored("a", meta, focus=500.0)
    b = _scored("b", meta, focus=5.0)
    bursts = group_bursts([a, b])
    suggest(bursts)
    assert a.ai_best and a.keeper_score > b.keeper_score
    assert 1 <= a.suggested_stars <= 5
    assert score_keeper(a) > score_keeper(b)
