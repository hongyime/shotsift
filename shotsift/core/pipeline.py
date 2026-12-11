"""Fast pipeline (SPEC T6): <=1280 px vision, ProcessPool, progress callback.

V13 budget: 2,000 x 24 MP scored <= 5 min on L390; first thumbnails <= 5 s.
"""

from __future__ import annotations

import logging
import os
from collections.abc import Callable
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, field
from typing import Any

import numpy as np

from .discover import Photo
from .metadata import MetadataReader, PhotoMeta
from .preview import preview_image
from .scoring import ScoredPhoto, compute_dhash_from_gray, group_bursts, suggest
from .vision import FaceDetector, exposure_clipping, laplacian_focus, resize_quality_image

logger = logging.getLogger(__name__)

# Worker-process globals (one detector + one metadata reader per process).
_W_DETECTOR: FaceDetector | None = None
_W_READER: MetadataReader | None = None


def _worker_init() -> None:
    global _W_DETECTOR, _W_READER
    import cv2

    cv2.setNumThreads(1)  # one thread per worker; parallelism is across processes
    _W_DETECTOR = FaceDetector()
    _W_READER = MetadataReader()


def _score_one(photo: Photo) -> dict[str, Any]:
    global _W_DETECTOR, _W_READER
    if _W_DETECTOR is None:
        _W_DETECTOR = FaceDetector()
    if _W_READER is None:
        _W_READER = MetadataReader()
    meta = _W_READER.read(photo.primary_path)
    img = preview_image(photo.jpeg_path or photo.primary_path, max_px=960, orientation=meta.orientation)
    if img is None and photo.raw_path:
        img = preview_image(photo.raw_path, max_px=960, orientation=meta.orientation)
    if img is None:
        return {
            "pid": photo.pid,
            "meta": meta.to_dict(),
            "preview_ok": False,
            "faces": [],
            "focus_score": 0.0,
            "black_clip": 1.0,
            "white_clip": 0.0,
            "blink": False,
            "dhash": 0,
        }
    arr = np.asarray(img)
    import cv2

    bgr = cv2.cvtColor(arr, cv2.COLOR_RGB2BGR)
    gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
    faces = _W_DETECTOR.detect(bgr, gray)
    quality = resize_quality_image(gray)
    exposure = exposure_clipping(quality)
    return {
        "pid": photo.pid,
        "meta": meta.to_dict(),
        "preview_ok": True,
        "faces": [(f.box, f.eyes_open, f.confidence) for f in faces],
        "focus_score": laplacian_focus(quality),
        "black_clip": exposure["black_clip"],
        "white_clip": exposure["white_clip"],
        "blink": bool(faces) and not any(f.eyes_open for f in faces),
        "dhash": compute_dhash_from_gray(quality),
    }


def _score_one_safe(photo: Photo) -> dict[str, Any]:
    """_score_one with per-photo isolation (V27): a failure becomes a no-preview record."""
    try:
        return _score_one(photo)
    except Exception as exc:  # noqa: BLE001 - one bad photo must not abort the scan
        logger.warning("scoring failed for %s: %s", photo.pid, exc)
        try:
            meta = MetadataReader().read(photo.primary_path).to_dict()
        except Exception:  # noqa: BLE001 - metadata is best-effort here
            meta = PhotoMeta().to_dict()
        return {
            "pid": photo.pid,
            "meta": meta,
            "preview_ok": False,
            "faces": [],
            "focus_score": 0.0,
            "black_clip": 1.0,
            "white_clip": 0.0,
            "blink": False,
            "dhash": 0,
        }


@dataclass
class PipelineResult:
    photos: list[Photo] = field(default_factory=list)
    scored: list[ScoredPhoto] = field(default_factory=list)
    bursts: list[list[ScoredPhoto]] = field(default_factory=list)

    def summary(self) -> dict[str, Any]:
        return {
            "photo_count": len(self.photos),
            "scored_count": len(self.scored),
            "preview_ok_count": sum(s.preview_ok for s in self.scored),
            "burst_count": len(self.bursts),
            "ai_best_count": sum(s.ai_best for s in self.scored),
            "hint_counts": {
                h: sum(s.ai_hint == h for s in self.scored)
                for h in ("Best", "Soft", "Blink", "Dark", "Bright")
            },
        }


def _meta_from_dict(d: dict[str, Any]) -> PhotoMeta:
    from datetime import datetime

    captured = datetime.fromisoformat(d["captured_at"]) if d.get("captured_at") else None
    return PhotoMeta(
        captured_at=captured,
        subsec=d.get("subsec", 0.0),
        make=d.get("make", ""),
        model=d.get("model", ""),
        width=d.get("width", 0),
        height=d.get("height", 0),
        orientation=d.get("orientation", 1),
        sequence=d.get("sequence"),
        source=d.get("source", "mtime"),
    )


def score_photos(
    photos: list[Photo],
    workers: int | None = None,
    progress: Callable[[str, int, int], None] | None = None,
    use_pool: bool = True,
    score_cache: Any = None,
) -> PipelineResult:
    """Score photos; progress(phase, done, total). Sequential for 1 worker/small sets.

    With a score_cache (T25/V15), unchanged files are served from cache with
    no decode/detect; only misses go through the pool/sequential path.
    """
    if workers is None:
        workers = max(1, (os.cpu_count() or 2) - 1)
    total = len(photos)

    def _source(photo: Photo) -> str:
        return photo.jpeg_path or photo.primary_path

    hits: dict[str, dict[str, Any]] = {}
    misses: list[Photo] = []
    if score_cache is not None:
        for photo in photos:
            payload = score_cache.get(_source(photo))
            if payload is not None and payload.get("pid") == photo.pid:
                hits[photo.pid] = payload
            else:
                misses.append(photo)
    else:
        misses = list(photos)
    done = len(hits)
    if progress and hits:
        progress("scoring", done, total)

    raw_results: list[dict[str, Any]] = []
    if use_pool and workers > 1 and len(misses) > 4:
        try:
            import multiprocessing

            # spawn (not fork): fork after OpenCV/pytest threads can deadlock
            # the child; spawn is also the only option on Windows.
            ctx = multiprocessing.get_context("spawn")
            with ProcessPoolExecutor(max_workers=workers, initializer=_worker_init, mp_context=ctx) as ex:
                for i, res in enumerate(ex.map(_score_one_safe, misses, chunksize=4), 1):
                    raw_results.append(res)
                    if progress:
                        progress("scoring", done + i, total)
        except Exception as exc:  # noqa: BLE001 - fall back to sequential (e.g. restricted env)
            logger.warning("ProcessPool failed (%s); scoring sequentially", exc)
            raw_results = []
    if len(raw_results) != len(misses):
        _worker_init()
        raw_results = []
        for i, photo in enumerate(misses, 1):
            raw_results.append(_score_one_safe(photo))
            if progress:
                progress("scoring", done + i, total)

    if score_cache is not None:
        by_pid_miss = {r["pid"]: r for r in raw_results}
        for photo in misses:
            res = by_pid_miss.get(photo.pid)
            if res is not None:
                score_cache.put(_source(photo), res)
    raw_results.extend(hits.values())

    by_pid = {r["pid"]: r for r in raw_results}
    scored: list[ScoredPhoto] = []
    from .vision import FaceResult

    for photo in photos:
        r = by_pid.get(photo.pid)
        if r is None:
            continue
        faces = [FaceResult(box=tuple(b), eyes_open=o, confidence=c) for b, o, c in r.get("faces", [])]
        scored.append(
            ScoredPhoto(
                photo=photo,
                meta=_meta_from_dict(r["meta"]),
                faces=faces,
                focus_score=r["focus_score"],
                black_clip=r["black_clip"],
                white_clip=r["white_clip"],
                blink=r["blink"],
                dhash=r.get("dhash", 0),
                preview_ok=r.get("preview_ok", False),
            )
        )
    result = PipelineResult(photos=list(photos), scored=scored)
    result.bursts = group_bursts(scored)
    suggest(result.bursts)
    if progress:
        progress("done", total, total)
    return result
