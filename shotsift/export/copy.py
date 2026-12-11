"""Export selection + copy engine (SPEC T18/T19/T29/T30, C4/C7, V5, V10, V19, V20)."""

from __future__ import annotations

import contextlib
import csv
import io
import json
import shutil
from collections.abc import Callable
from pathlib import Path
from typing import Any

from ..library.filenames import display_name, safe_filename
from .docs import export_docs_text
from .resolve_support import is_supported
from .tiff import TiffError, make_tiff, tiff_estimate_bytes
from .xmp import render_xmp

STATE_NAME = "SHOTSIFT-EXPORT-STATE.json"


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


def _validate(kinds: str, resolve_mode: str) -> None:
    if kinds not in ("raw", "jpeg", "both"):
        raise ValueError("kinds must be raw|jpeg|both")
    if resolve_mode not in ("auto", "always", "never"):
        raise ValueError("resolve_mode must be auto|always|never")


def plan_export(
    photos: list[dict[str, Any]], min_rating: int = 3, kinds: str = "both", resolve_mode: str = "auto"
) -> dict[str, Any]:
    """Shared selection/plan for estimate (T29) and execution (T18/T30) — one source of truth (V19)."""
    _validate(kinds, resolve_mode)
    chosen = select_photos(photos, min_rating)
    work: list[tuple[dict[str, Any], str, str]] = []
    failures: list[dict[str, str]] = []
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
    tiff_sources: list[str] = []
    for photo, src_str, kind_label in work:
        if kind_label != "raw":
            continue
        if resolve_mode == "always" or resolve_mode == "auto" and not _raw_supported(photo, src_str):
            tiff_sources.append(src_str)
    return {"chosen": chosen, "work": work, "failures": failures, "tiff_sources": tiff_sources}


def _raw_supported(photo: dict[str, Any], src_str: str) -> bool:
    return is_supported(photo.get("make", ""), photo.get("model", ""), Path(src_str).suffix)


def estimate_export(
    photos: list[dict[str, Any]], min_rating: int = 3, kinds: str = "both", resolve_mode: str = "auto"
) -> dict[str, Any]:
    """Preflight estimate (C7/V19): same plan as run_export, no files written."""
    plan = plan_export(photos, min_rating, kinds, resolve_mode)
    files_by_kind = {"raw": 0, "jpeg": 0, "tiff": 0}
    source_bytes = 0
    for _photo, src_str, kind_label in plan["work"]:
        files_by_kind[kind_label] = files_by_kind.get(kind_label, 0) + 1
        with contextlib.suppress(OSError):  # missing source counts as 0 bytes
            source_bytes += Path(src_str).stat().st_size
    files_by_kind["tiff"] = len(plan["tiff_sources"])
    return {
        "photos": len(plan["chosen"]),
        "files_by_kind": files_by_kind,
        "source_bytes": source_bytes,
        "tiff_count": len(plan["tiff_sources"]),
        "tiff_estimated_bytes": sum(tiff_estimate_bytes(s) for s in plan["tiff_sources"]),
        "failures": plan["failures"],
    }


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


class _ExportState:
    """Per-file recorded copies for resumable export (T30/V20)."""

    def __init__(self, event_dir: Path) -> None:
        self.path = event_dir / STATE_NAME
        self.files: dict[str, dict[str, Any]] = {}
        self._pending = 0
        if self.path.exists():
            try:
                data = json.loads(self.path.read_text(encoding="utf-8"))
                if isinstance(data.get("files"), dict):
                    self.files = data["files"]
            except (OSError, ValueError):
                self.files = {}

    def get(self, key: str) -> dict[str, Any] | None:
        return self.files.get(key)

    def record(self, key: str, dest_rel: str, size: int) -> None:
        self.files[key] = {"dest": dest_rel, "size": size}
        self._pending += 1
        if self._pending >= 25:  # V36: flush periodically, not per file; resume re-verifies sizes (V24)
            self.flush()

    def flush(self) -> None:
        if not self._pending:
            return
        tmp = self.path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps({"version": 1, "files": self.files}, indent=1), encoding="utf-8")
        tmp.replace(self.path)
        self._pending = 0


def _row(
    photo: dict[str, Any], dest_name: str, kind_label: str, supported: Any, folder: str
) -> dict[str, Any]:
    return {
        "file": dest_name,
        "kind": kind_label,
        "rating": photo.get("rating"),
        "ai_hint": photo.get("ai_hint", ""),
        "capture_time": photo.get("captured_at") or "",
        "camera": f"{photo.get('make', '')} {photo.get('model', '')}".strip(),
        "resolve_supported": supported,
        "folder": folder,
    }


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
    """Copy keepers to <dest>/<event>/<rating>/ per C4. Resumable via export state (V20)."""
    plan = plan_export(photos, min_rating, kinds, resolve_mode)
    chosen = plan["chosen"]
    work = plan["work"]
    failures: list[dict[str, str]] = list(plan["failures"])
    event_dir = Path(dest_root) / (safe_filename(event_name) or "event")
    event_dir.mkdir(parents=True, exist_ok=True)
    tiff_root = event_dir / "_resolve_tiff"
    taken: set[Path] = set()
    rows: list[dict[str, Any]] = []
    state = _ExportState(event_dir)
    resumed = 0

    def _resumed_dest(key: str, src: Path, folder: str, *, tiff: bool = False) -> Path | None:
        # V24: resume only when size and rating folder both match the current
        # plan. TIFFs compare against the recorded TIFF size, never the RAW size.
        entry = state.get(key)
        if not entry:
            return None
        dest = event_dir / entry["dest"]
        try:
            if not dest.exists():
                return None
            want = entry["size"] if tiff else src.stat().st_size
            if dest.stat().st_size != entry["size"] or entry["size"] != want:
                with contextlib.suppress(OSError):  # truncated recorded copy: regenerate under same name
                    dest.unlink()
                taken.discard(dest)
                return None
        except OSError:
            return None
        if dest.parent.name != folder:
            with contextlib.suppress(OSError):  # our stale copy in the old rating folder
                dest.unlink()
            taken.discard(dest)
            return None
        taken.add(dest)
        return dest

    def _remove_partial(path: Path | None) -> None:
        if path is not None:
            with contextlib.suppress(OSError):
                path.unlink(missing_ok=True)

    for i, (photo, src_str, kind_label) in enumerate(work, 1):
        src = Path(src_str)
        folder = rating_folder(photo)
        supported = _raw_supported(photo, src_str) if kind_label == "raw" else True
        key = f"{kind_label}|{src}"
        dest = _resumed_dest(key, src, folder)
        created: Path | None = None
        try:
            if dest is not None:
                resumed += 1
            else:
                dest = _unique(event_dir / folder / display_name(src.name), taken)
                dest.parent.mkdir(parents=True, exist_ok=True)
                created = dest
                ok = _copy_verified(src, dest) if src.exists() else False
                if not ok:
                    _remove_partial(dest)  # V25: never leave a half-made keeper behind
                    created = None
                    failures.append({"file": src.name, "error": "copy failed or size mismatch"})
                    if progress:
                        progress(i, len(work), dest.name)
                    continue
                state.record(key, str(dest.relative_to(event_dir)), dest.stat().st_size)
                created = None
            rows.append(_row(photo, dest.name, kind_label, supported if kind_label == "raw" else "", folder))
            if xmp:
                sidecar = dest.with_suffix(dest.suffix + ".xmp")
                sidecar.write_text(
                    render_xmp(
                        int(photo.get("rating") or 0),
                        keywords=[photo.get("ai_hint", "")] if photo.get("ai_hint") else [],
                    ),
                    encoding="utf-8",
                )
            if kind_label == "raw" and (
                resolve_mode == "always" or (resolve_mode == "auto" and not supported)
            ):
                tkey = f"tiff|{src}"
                tiff_dest = _resumed_dest(tkey, src, folder, tiff=True)
                if tiff_dest is None:
                    tiff_dest = _unique(tiff_root / folder / (dest.stem + ".tiff"), taken)
                    try:
                        make_tiff(src, tiff_dest)
                        state.record(tkey, str(tiff_dest.relative_to(event_dir)), tiff_dest.stat().st_size)
                    except TiffError as exc:
                        _remove_partial(tiff_dest)
                        failures.append({"file": src.name, "error": f"TIFF failed: {exc}"})
                        tiff_dest = None
                if tiff_dest is not None:
                    rows.append(_row(photo, tiff_dest.name, "tiff", True, f"_resolve_tiff/{folder}"))
        except OSError as exc:
            _remove_partial(created)
            failures.append({"file": src.name, "error": str(exc)})
        if progress:
            progress(i, len(work), dest.name)

    state.flush()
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
    (event_dir / "SHOTSIFT-EXPORT.txt").write_text(export_docs_text(kinds), encoding="utf-8")
    return {
        "event_dir": str(event_dir),
        "exported": len(rows),
        "photos": len(chosen),
        "failures": failures,
        "manifest": str(event_dir / "manifest.csv"),
        "resumed": resumed,
    }
