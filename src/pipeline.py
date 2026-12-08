"""Culling pipeline as a library: paths in, scored and burst-rated frames out.

Shared by the CLI (src.main) and the web app (src.web).
"""
from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import Any

import cv2

from .ingest import Frame, read_frame
from .scoring import ScoredFrame, group_bursts, rate_burst_best
from .vision import FaceDetector, exposure_clipping, laplacian_focus, resize_quality_image


@dataclass
class PipelineResult:
    frames: list[Frame] = field(default_factory=list)
    scored: list[ScoredFrame] = field(default_factory=list)
    bursts: list[list[ScoredFrame]] = field(default_factory=list)
    unreadable: list[str] = field(default_factory=list)

    def summary(self) -> dict[str, Any]:
        return {
            "discovered_frame_count": len(self.frames),
            "scored_frame_count": len(self.scored),
            "unreadable_frame_count": len(self.unreadable),
            "burst_count": len(self.bursts),
            "keeper_count": sum(s.is_burst_best for s in self.scored),
            "star_rating_counts": {
                str(stars): sum(s.star_rating == stars for s in self.scored) for stars in range(1, 6)
            },
        }


def score_frame(frame: Frame, detector: FaceDetector) -> ScoredFrame | None:
    img = cv2.imread(frame.path)
    if img is None:
        return None
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    faces = detector.detect(img, gray)
    quality = resize_quality_image(gray)
    exposure = exposure_clipping(quality)
    return ScoredFrame(
        frame=frame,
        faces=faces,
        focus_score=laplacian_focus(quality),
        black_clip=exposure["black_clip"],
        white_clip=exposure["white_clip"],
        blink=bool(faces) and not any(f.eyes_open for f in faces),
    )


def score_frames(frames: list[Frame], detector: FaceDetector | None = None) -> PipelineResult:
    detector = detector or FaceDetector()
    result = PipelineResult(frames=list(frames))
    for frame in frames:
        scored = score_frame(frame, detector)
        if scored is None:
            result.unreadable.append(frame.path)
        else:
            result.scored.append(scored)
    result.bursts = group_bursts(result.scored)
    rate_burst_best(result.bursts)
    return result


def score_paths(paths: Iterable[str], detector: FaceDetector | None = None) -> PipelineResult:
    return score_frames([read_frame(p) for p in paths], detector)
