"""Export selection + copy engine (SPEC T18/T19, C4, V5, V10)."""

from __future__ import annotations

import csv
import io
import shutil
from collections.abc import Callable
from pathlib import Path
from typing import Any

from ..library.filenames import display_name
from .docs import export_docs_text
from .resolve_support import is_supported
from .tiff import TiffError, make_tiff
from .xmp import render_xmp


def rating_folder(photo: dict[str, Any]) -> str:
    rating = photo.get("rating") or 0
    if photo.get("rejected") or rating <= 0:
        return "Rejected"
    return "1 star" if rating == 1 else f"{rating} stars"


def select_photos(photos: list[dict[str, Any]], min_rating: int = 3) -> list[dict[str, Any]]:
    return sorted(
        (p for p in photos if not p.get("rejected") and (p.get("rating") or 0) >= min_rating),
        key=lambda p: (-(p.get("rating") or 0), p.get("pid", "")),
    )


def _unique(dest: Path, taken: set[Path]) -> Path:
    if dest not in taken and not dest.exists():
        taken.add(dest)
        return dest
    n = 2
    while True:
        cand = dest.with_name(f"{dest.stem}-{n}{dest.suffix}")
        if cand not in taken and not cand.exists():
            taken.add(cand)
            return cand
        n += 1


def _copy_verified(src: Path, dest: Path) -> bool:
    shutil.copy2(src, dest)
    try:
        return dest.stat().st_size == src.stat().st_size
    except OSError:
        return False


def run_export(
    photos: list[dict[str, Any]],
    dest_root: str | Path,
    event_name: str,
    min_rating: int = 3,
    kinds: str = "both",
    resolve_mode: str = "auto",
    xmp: bool = False,
    progress: Callable[[int, int, str], None] | None = None,
) -> dict[str, Any]:
    """Copy keepers to <dest>/<event>/<rating>/ per C4. Returns stats + per-file failures (V5)."""
    if kinds not in ("raw", "jpeg", "both"):
        raise ValueError("kinds must be raw|jpeg|both")
    if resolve_mode not in ("auto", "always", "never"):
        raise ValueError("resolve_mode must be auto|always|never")
    chosen = select_photos(photos, min_rating)
    from ..library.filenames import safe_filename

    event_dir = Path(dest_root) / (safe_filename(event_name) or "event")
    event_dir.mkdir(parents=True, exist_ok=True)
    tiff_root = event_dir / "_resolve_tiff"
    taken: set[Path] = set()
    rows: list[dict[str, Any]] = []
    failures: list[dict[str, str]] = []
    # Flatten work list: (photo, source_path, kind_label)
    work: list[tuple[dict[str, Any], str, str]] = []
    for photo in chosen:
        if kinds in ("raw", "both") and photo.get("raw_path"):
            work.append((photo, photo["raw_path"], "raw"))
        if kinds in ("jpeg", "both"):
            jpeg = photo.get("jpeg_path") or photo.get("other_path")
            if jpeg:
                work.append((photo, jpeg, "jpeg"))
        if kinds == "raw" and not photo.get("raw_path"):
            failures.append({"file": photo.get("pid", ""), "error": "no RAW file for this photo"})
        if kinds == "jpeg" and not (photo.get("jpeg_path") or photo.get("other_path")):
            failures.append({"file": photo.get("pid", ""), "error": "no JPEG file for this photo"})

    for i, (photo, src_str, kind_label) in enumerate(work, 1):
        src = Path(src_str)
        folder = rating_folder(photo)
        supported = True
        if kind_label == "raw":
            supported = is_supported(photo.get("make", ""), photo.get("model", ""), src.suffix)
        dest = _unique(event_dir / folder / display_name(src.name), taken)
        try:
            dest.parent.mkdir(parents=True, exist_ok=True)
            ok = _copy_verified(src, dest) if src.exists() else False
            if not ok:
                failures.append({"file": src.name, "error": "copy failed or size mismatch"})
                continue
            rows.append(
                {
                    "file": dest.name,
                    "kind": kind_label,
                    "rating": photo.get("rating"),
                    "ai_hint": photo.get("ai_hint", ""),
                    "capture_time": photo.get("captured_at") or "",
                    "camera": f"{photo.get('make', '')} {photo.get('model', '')}".strip(),
                    "resolve_supported": supported if kind_label == "raw" else "",
                    "folder": folder,
                }
            )
            if xmp:
                sidecar = dest.with_suffix(dest.suffix + ".xmp")
                sidecar.write_text(
                    render_xmp(
                        int(photo.get("rating") or 0),
                        keywords=[photo.get("ai_hint", "")] if photo.get("ai_hint") else [],
                    ),
                    encoding="utf-8",
                )
            # TIFF fallback (V10)
            if kind_label == "raw" and (
                resolve_mode == "always" or (resolve_mode == "auto" and not supported)
            ):
                tiff_dest = _unique(tiff_root / folder / (dest.stem + ".tiff"), taken)
                try:
                    make_tiff(src, tiff_dest)
                    rows.append(
                        {
                            "file": tiff_dest.name,
                            "kind": "tiff",
                            "rating": photo.get("rating"),
                            "ai_hint": photo.get("ai_hint", ""),
                            "capture_time": photo.get("captured_at") or "",
                            "camera": f"{photo.get('make', '')} {photo.get('model', '')}".strip(),
                            "resolve_supported": True,
                            "folder": f"_resolve_tiff/{folder}",
                        }
                    )
                except TiffError as exc:
                    failures.append({"file": src.name, "error": f"TIFF failed: {exc}"})
        except OSError as exc:
            failures.append({"file": src.name, "error": str(exc)})
        if progress:
            progress(i, len(work), dest.name)

    # manifest.csv (C4)
    buf = io.StringIO()
    writer = csv.DictWriter(
        buf,
        fieldnames=[
            "file",
            "kind",
            "rating",
            "ai_hint",
            "capture_time",
            "camera",
            "resolve_supported",
            "folder",
        ],
        lineterminator="\n",
    )
    writer.writeheader()
    writer.writerows(rows)
    (event_dir / "manifest.csv").write_text(buf.getvalue(), encoding="utf-8")
    # Single-source docs (V9)
    (event_dir / "SHOTSIFT-EXPORT.txt").write_text(export_docs_text(kinds), encoding="utf-8")
    return {
        "event_dir": str(event_dir),
        "exported": len(rows),
        "photos": len(chosen),
        "failures": failures,
        "manifest": str(event_dir / "manifest.csv"),
    }
