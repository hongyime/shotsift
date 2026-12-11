"""Finish/Restore file moves (SPEC T17, C5, V1/V2): never delete, pairs together, reversible."""

from __future__ import annotations

import os
import shutil
from pathlib import Path
from typing import Any

REJECTED_DIRNAME = "_rejected"
REJECTED_TXT = "SHOTSIFT-REJECTED.txt"


class MovesError(RuntimeError):
    pass


def _unique_dest(dest: Path) -> Path:
    if not dest.exists():
        return dest
    stem, suffix, parent = dest.stem, dest.suffix, dest.parent
    n = 2
    while True:
        cand = parent / f"{stem}-{n}{suffix}"
        if not cand.exists():
            return cand
        n += 1


def finish(store: Any, session_id: int, photos: list[dict[str, Any]]) -> dict[str, Any]:
    """Move rejected photos' files into <dir>/_rejected/. Rolls back on any failure."""
    rejected = [p for p in photos if p.get("rejected") and not p.get("moved")]
    # Preflight: every source dir must be writable; fail clean before moving anything.
    dirs = {str(Path(p["primary_path"]).parent) for p in rejected if p.get("primary_path")}
    for d in dirs:
        if not os.access(d, os.W_OK):
            raise MovesError(f"Source folder is read-only, cannot Finish: {d}")
    moved: list[tuple[int, str, str, str]] = []  # move row id, pid, from, to
    rejected_txt: dict[str, list[str]] = {}
    errors: list[dict[str, str]] = []
    already = {m["from_path"] for m in store.pending_finish_moves(session_id)}
    try:
        for photo in rejected:
            complete = bool(photo.get("paths"))
            for src in photo.get("paths", []):
                src_path = Path(src)
                if not src_path.exists():
                    if str(src_path) in already:
                        continue  # moved by an earlier partial Finish; counts as done (V29 retry)
                    errors.append(
                        {"pid": photo["pid"], "file": src_path.name, "error": "source file missing"}
                    )
                    complete = False
                    continue
                dest_dir = src_path.parent / REJECTED_DIRNAME
                dest_dir.mkdir(parents=True, exist_ok=True)
                dest = _unique_dest(dest_dir / src_path.name)
                shutil.move(str(src_path), str(dest))
                move_id = store.record_move(session_id, photo["pid"], "finish", str(src_path), str(dest))
                moved.append((move_id, photo["pid"], str(src_path), str(dest)))
                already.add(str(src_path))
                rejected_txt.setdefault(str(dest_dir), []).append(str(src_path))
            store.set_moved(session_id, photo["pid"], complete)
    except Exception as exc:
        # Roll back completed moves; never leave a half-finished Finish.
        for _mid, pid, src, dest in reversed(moved):
            try:
                Path(dest).parent.mkdir(parents=True, exist_ok=True)
                shutil.move(dest, src)
                store.set_moved(session_id, pid, False)
            except OSError:
                pass
        raise MovesError(f"Finish failed and was rolled back: {exc}") from exc
    for rejected_dir, originals in rejected_txt.items():
        txt = Path(rejected_dir) / REJECTED_TXT
        lines = sorted(set(originals))
        existing = txt.read_text(encoding="utf-8").splitlines() if txt.exists() else []
        txt.write_text("\n".join(sorted(set(existing) | set(lines))) + "\n", encoding="utf-8")
    return {
        "moved_files": len(moved),
        "photos": len({m[1] for m in moved}),
        "rejected_dirs": sorted(rejected_txt),
        "errors": errors,
    }


def restore(store: Any, session_id: int) -> dict[str, Any]:
    """Move finished files back to original paths. Idempotent (no pending moves = no-op)."""
    pending = store.pending_finish_moves(session_id)
    restored = 0
    errors: list[dict[str, str]] = []
    pids: set[str] = set()
    for move in pending:
        dest, src = Path(move["to_path"]), Path(move["from_path"])
        if not dest.exists():
            errors.append({"pid": move["pid"], "file": dest.name, "error": "finished file missing"})
            continue
        src.parent.mkdir(parents=True, exist_ok=True)
        target = _unique_dest(src) if src.exists() else src
        shutil.move(str(dest), str(target))
        store.mark_restored(move["id"])
        store.set_moved(session_id, move["pid"], False)
        restored += 1
        pids.add(move["pid"])
    return {"restored_files": restored, "photos": len(pids), "errors": errors}
