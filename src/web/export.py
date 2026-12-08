"""Build the XMP-sidecar zip a photographer imports into Lightroom / Capture One."""
from __future__ import annotations

import csv
import io
import json
import re
import zipfile
from collections import Counter
from pathlib import Path

from ..output import render_xmp
from .files import display_name
from .store import FrameRecord, Job


def _unique(name: str, taken: set[str]) -> str:
    if name not in taken:
        return name
    stem, dot, ext = name.partition(".")
    n = 2
    while f"{stem}-{n}{dot}{ext}" in taken:
        n += 1
    return f"{stem}-{n}{dot}{ext}"


def build_export_zip(job: Job, frames: list[FrameRecord]) -> bytes:
    buf = io.BytesIO()
    taken: set[str] = set()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for frame in sorted(frames, key=lambda f: f.id or 0):
            name = _unique(display_name(frame.original_name) + ".xmp", taken)
            taken.add(name)
            keywords = ["shotsift-best"] if frame.is_best else []
            zf.writestr(name, render_xmp(frame.effective_rating, keywords=keywords))
        counts = Counter(f.effective_rating for f in frames)
        zf.writestr("summary.json", json.dumps({
            "job": {"id": job.id, "name": job.name, "created_at": job.created_at},
            "pipeline_summary": job.summary,
            "frame_count": len(frames),
            "override_count": sum(f.override_rating is not None for f in frames),
            "effective_rating_counts": {str(r): counts.get(r, 0) for r in range(6)},
        }, indent=2) + "\n")
    return buf.getvalue()


# --- photo export for DaVinci Resolve -----------------------------------------------------------
# Resolve does not read XMP star ratings, so the rating travels two ways:
#   1. folders per rating ("5 stars/", "4 stars/", …) → bins when the folder is added to the Media Pool
#   2. resolve_metadata.csv (File Name, Keywords, Comments) → File > Import Metadata To > Media Pool

HOW_TO = """ShotSift export: {name}
==========================================

Photos are sorted into one folder per rating ("5 stars", "4 stars", ...).

DaVinci Resolve
1. Unzip this file.
2. In the Media page, drag the "{folder}" folder into the Media Pool.
   (Or right-click the Media Storage folder > "Add Folder and SubFolders into Media Pool (Create Bins)".)
   Each rating folder becomes its own bin.
3. Optional: File > Import Metadata To > Media Pool, choose resolve_metadata.csv and
   match using filename. This adds keywords ("5 stars", "best of burst", "shotsift")
   and a comment with the ShotSift score, which you can use for Smart Bins.

Any photo app or file browser
- The folders are ordinary folders of the original, untouched photo files.
"""


def export_folder_name(name: str) -> str:
    base = re.sub(r"[^\w .-]", "_", re.split(r"[\\/]", name or "")[-1]).strip(" .")
    return base[:80].strip(" .") or "ShotSift export"


def _rating_folder(rating: int) -> str:
    if rating <= 0:
        return "Rejected"
    return f"{rating} star" if rating == 1 else f"{rating} stars"


def build_photo_export(job: Job, frames: list[FrameRecord], originals: Path, dest: Path,
                       min_rating: int = 3) -> int:
    """Write the zip to dest; return the number of photos included."""
    chosen = sorted((f for f in frames if f.effective_rating >= min_rating),
                    key=lambda f: (-f.effective_rating, f.id or 0))
    folder = export_folder_name(job.name)
    taken: set[str] = set()
    rows = []
    with zipfile.ZipFile(dest, "w", zipfile.ZIP_STORED) as zf:
        for frame in chosen:
            file_name = _unique(display_name(frame.original_name), taken)
            taken.add(file_name)
            rating = frame.effective_rating
            zf.write(originals / frame.stored_name, f"{folder}/{_rating_folder(rating)}/{file_name}")
            keywords = ["shotsift", "rejected" if rating <= 0 else _rating_folder(rating)]
            if frame.is_best:
                keywords.append("best of burst")
            if frame.blink:
                keywords.append("blink")
            rows.append({
                "File Name": file_name,
                "Keywords": ", ".join(keywords),
                "Comments": (f"ShotSift rating {rating}/5"
                             + (" (edited)" if frame.override_rating is not None else "")
                             + f"; keeper score {frame.keeper_score:.2f}; burst {frame.burst_id + 1}"),
            })
        csv_buf = io.StringIO()
        writer = csv.DictWriter(csv_buf, fieldnames=["File Name", "Keywords", "Comments"],
                                lineterminator="\r\n")
        writer.writeheader()
        writer.writerows(rows)
        zf.writestr(f"{folder}/resolve_metadata.csv", csv_buf.getvalue(), compress_type=zipfile.ZIP_DEFLATED)
        zf.writestr(f"{folder}/HOW-TO-IMPORT.txt", HOW_TO.format(name=job.name, folder=folder),
                    compress_type=zipfile.ZIP_DEFLATED)
    return len(chosen)
