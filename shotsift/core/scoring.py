"""Scoring: burst grouping (time, then sequence+dHash fallback) + AI hints (SPEC T7).

rate_burst_best from v0.2 becomes suggest(): it sets ai_best/ai_hint and a
suggested star value — never a user rating (V6).
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import timedelta

import cv2
import numpy as np

from .discover import Photo
from .metadata import PhotoMeta
from .vision import FaceResult

BURST_WINDOW = timedelta(seconds=3)
BURST_MAX_SPAN = timedelta(seconds=10)  # a held shutter chain splits into multiple bursts (V32)
KEEPER_THRESHOLD = 0.55
DHASH_DISTANCE_MAX = 10  # Hamming distance (of 64) for "same burst" neighbours


@dataclass
class ScoredPhoto:
    photo: Photo
    meta: PhotoMeta
    faces: list[FaceResult] = field(default_factory=list)
    focus_score: float = 0.0
    black_clip: float = 0.0
    white_clip: float = 0.0
    blink: bool = False
    keeper_score: float = 0.0
    burst_id: int = -1
    burst_size: int = 1
    ai_best: bool = False
    ai_hint: str = ""  # Best | Soft | Blink | Dark | Bright | ""
    suggested_stars: int = 0
    dhash: int = 0
    preview_ok: bool = True

    @property
    def pid(self) -> str:
        return self.photo.pid


def dhash(gray: np.ndarray) -> int:
    small = cv2.resize(gray, (9, 8), interpolation=cv2.INTER_AREA)
    diff = small[:, 1:] > small[:, :-1]
    value = 0
    for bit in diff.ravel():
        value = (value << 1) | int(bit)
    return value


def hamming(a: int, b: int) -> int:
    return bin(a ^ b).count("1")


def compute_dhash_from_gray(gray: np.ndarray) -> int:
    return dhash(gray)


def group_bursts(scored: list[ScoredPhoto]) -> list[list[ScoredPhoto]]:
    """Group by camera; time-based when capture times are real, else sequence+dHash.

    Time grouping applies only to photos whose capture time came from EXIF
    (source pyexiv2/pillow with a captured_at). Others fall back to adjacent
    sequence numbers within a small gap + visual similarity (T7).
    """
    bursts: list[list[ScoredPhoto]] = []
    by_camera: dict[str, list[ScoredPhoto]] = {}
    for s in scored:
        by_camera.setdefault(s.meta.camera_key, []).append(s)

    for frames in by_camera.values():
        timed: list[ScoredPhoto] = []
        untimed: list[ScoredPhoto] = []
        for s in frames:  # one pass; the old `s not in timed` scan was O(n^2) (V48)
            if s.meta.captured_at and s.meta.source in ("pyexiv2", "pillow"):
                timed.append(s)
            else:
                untimed.append(s)
        timed.sort(key=lambda s: s.meta.captured_at)  # type: ignore[arg-type]
        current: list[ScoredPhoto] = []
        for s in timed:
            if (
                current
                and (s.meta.captured_at - current[-1].meta.captured_at) <= BURST_WINDOW  # type: ignore[operator]
                and (s.meta.captured_at - current[0].meta.captured_at) <= BURST_MAX_SPAN  # type: ignore[operator]
            ):
                current.append(s)
                continue
            if current:
                bursts.append(current)
            current = [s]
        if current:
            bursts.append(current)

        # Fallback: file-sequence adjacency + dHash similarity.
        if untimed:
            seq_sorted = sorted(
                untimed,
                key=lambda s: (s.meta.sequence if s.meta.sequence is not None else 1 << 30, s.pid),
            )
            group: list[ScoredPhoto] = []
            for s in seq_sorted:
                if not group:
                    group = [s]
                    continue
                prev = group[-1]
                seq_adjacent = (
                    s.meta.sequence is not None
                    and prev.meta.sequence is not None
                    and abs(s.meta.sequence - prev.meta.sequence) <= 2
                )
                similar = (
                    hamming(s.dhash, prev.dhash) <= DHASH_DISTANCE_MAX if (s.dhash or prev.dhash) else False
                )
                if seq_adjacent and similar:
                    group.append(s)
                elif seq_adjacent and not prev.dhash and not s.dhash:
                    group.append(s)  # no visual data: sequence alone groups a run
                else:
                    bursts.append(group)
                    group = [s]
            if group:
                bursts.append(group)

    for i, burst in enumerate(bursts):
        for s in burst:
            s.burst_id = i
            s.burst_size = len(burst)
    return bursts


def score_keeper(s: ScoredPhoto) -> float:
    score = 0.5
    focus_norm = min(1.0, max(0.0, (math.log10(s.focus_score + 1) - 1.0) / 2.3))
    score += 0.30 * focus_norm
    if s.blink:
        score -= 0.35
    score -= 0.20 * min(1.0, s.white_clip * 8)
    score -= 0.10 * min(1.0, s.black_clip * 8)
    if s.faces:
        score += 0.05
    return max(0.0, min(1.0, score))


def hint_for(s: ScoredPhoto) -> str:
    if s.blink:
        return "Blink"
    if s.white_clip > 0.08:
        return "Bright"
    if s.black_clip > 0.08:
        return "Dark"
    if s.focus_score < 20:
        return "Soft"
    return ""


def suggest(bursts: list[list[ScoredPhoto]]) -> None:
    """Set ai_best/ai_hint/suggested_stars. Never sets a user rating (V6)."""
    for burst in bursts:
        for s in burst:
            s.keeper_score = score_keeper(s)
            s.ai_best = False
            s.ai_hint = hint_for(s)
        if burst:
            best = max(burst, key=lambda s: s.keeper_score)
            if best.keeper_score >= KEEPER_THRESHOLD:
                best.ai_best = True
                if not best.ai_hint:
                    best.ai_hint = "Best"
        for s in burst:
            stars = 1 + int(round(s.keeper_score * 4))
            if s.ai_best:
                stars = max(3, stars)
            if s.blink:
                stars = min(2, stars)
            s.suggested_stars = max(1, min(5, stars))


# Back-compat alias (v0.2 name).
rate_burst_best = suggest


def burst_of(scored: list[ScoredPhoto], pid: str) -> list[ScoredPhoto]:
    for s in scored:
        if s.pid == pid:
            return [x for x in scored if x.burst_id == s.burst_id]
    return []
