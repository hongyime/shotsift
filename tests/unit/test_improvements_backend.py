"""T25-T33 backend: score cache (V15), resume state (V16), sort (V18),
export estimate/resume (V19/V20), undo history/redo (V21), cache admin (V22)."""

import sqlite3
from pathlib import Path

from shotsift.core.discover import Photo, discover
from shotsift.core.pipeline import score_photos
from shotsift.export.copy import estimate_export, run_export
from shotsift.library.cache import DerivativeCache
from shotsift.library.score_cache import ScoreCache
from shotsift.library.session import SessionStore
from tests.helpers import make_jpeg


def _photo(pid, rating=4, raw=None, jpeg=None, make="Canon", model="EOS R5", keeper=0.5):
    return {
        "pid": pid,
        "name": pid.rsplit(".", 1)[0],
        "kind": "RAW+JPG" if raw and jpeg else "JPG",
        "rating": rating,
        "rejected": False,
        "ai_hint": "Best",
        "captured_at": "2026-05-01T10:00:00",
        "make": make,
        "model": model,
        "raw_path": raw,
        "jpeg_path": jpeg,
        "other_path": None,
        "primary_path": raw or jpeg or "",
        "keeper_score": keeper,
    }


def test_score_cache_reuses_unchanged_and_rescores_changed(tmp_path: Path, monkeypatch):
    folder = tmp_path / "card"
    for i in range(3):
        make_jpeg(folder / f"IMG_000{i}.JPG", texture=True, color=(i * 60, 100, 140))
    cache = ScoreCache(tmp_path / "scores.db")
    photos = discover(folder)
    first = score_photos(photos, workers=1, use_pool=False, score_cache=cache)
    assert first.summary()["scored_count"] == 3

    import shotsift.core.pipeline as pipeline

    real_scorer = pipeline._score_one

    def boom(photo):
        raise AssertionError("_score_one must not run on a cache hit")

    monkeypatch.setattr(pipeline, "_score_one", boom)
    second = score_photos(photos, workers=1, use_pool=False, score_cache=cache)
    assert [s.focus_score for s in second.scored] == [s.focus_score for s in first.scored]

    calls = []

    def counting(photo):
        calls.append(photo.pid)
        return real_scorer(photo)

    monkeypatch.setattr(pipeline, "_score_one", counting)
    make_jpeg(folder / "IMG_0001.JPG", texture=True, color=(255, 0, 0), size=(800, 600))
    third = score_photos(photos, workers=1, use_pool=False, score_cache=cache)
    assert third.summary()["scored_count"] == 3
    assert calls == ["IMG_0001"]
    cache.close()


def test_v27_one_bad_photo_does_not_abort_sequential_scan(tmp_path: Path, monkeypatch):
    folder = tmp_path / "card"
    for i in range(3):
        make_jpeg(folder / f"IMG_000{i}.JPG", texture=True, color=(i * 60, 100, 140))
    import shotsift.core.pipeline as pipeline

    real_scorer = pipeline._score_one

    def flaky(photo):
        if photo.pid == "IMG_0001":
            raise RuntimeError("cv2 boom on one photo")
        return real_scorer(photo)

    monkeypatch.setattr(pipeline, "_score_one", flaky)
    result = score_photos(discover(folder), workers=1, use_pool=False)
    by_pid = {s.pid: s for s in result.scored}
    assert result.summary()["scored_count"] == 3
    assert by_pid["IMG_0001"].preview_ok is False
    assert by_pid["IMG_0000"].preview_ok and by_pid["IMG_0002"].preview_ok


def test_v36_progress_writer_throttles_writes():
    from shotsift.app.server import _ProgressWriter

    calls = []

    class FakeStore:
        def set_progress(self, sid, status, phase, done, total, error=""):
            calls.append((done, total))

    clock = [100.0]
    writer = _ProgressWriter(FakeStore(), 1, interval=0.25)
    writer._clock = lambda: clock[0]
    for i in range(100):
        writer("scoring", i, 100)
    assert len(calls) == 1  # burst of 100 callbacks at one instant -> one DB write
    clock[0] += 0.3
    writer("scoring", 100, 100)
    assert len(calls) == 2


def test_v36_score_cache_put_many(tmp_path: Path):
    folder = tmp_path / "card"
    jpgs = [make_jpeg(folder / f"IMG_000{i}.JPG") for i in range(3)]
    cache = ScoreCache(tmp_path / "scores.db")
    cache.put_many([(p, {"pid": f"IMG_000{i}", "v": i}) for i, p in enumerate(jpgs)])
    assert [cache.get(p)["v"] for p in jpgs] == [0, 1, 2]
    cache.close()


def test_v36_export_state_flushes_periodically(tmp_path: Path, monkeypatch):
    import shotsift.export.copy as copy_mod

    flushes = []
    real_flush = copy_mod._ExportState.flush

    def counting(self):
        flushes.append(1)
        return real_flush(self)

    monkeypatch.setattr(copy_mod._ExportState, "flush", counting)
    src_dir = tmp_path / "card"
    photos = []
    for i in range(30):
        jpg = make_jpeg(src_dir / f"IMG_{i:04d}.JPG", size=(32, 24))
        photos.append(_photo(f"IMG_{i:04d}.JPG", 5, jpeg=str(jpg)))
    run_export(photos, tmp_path / "out", "evt", min_rating=3, kinds="jpeg", resolve_mode="never")
    assert 1 <= len(flushes) <= 3  # every 25 files + final, not once per file (30)
    import json as _json

    data = _json.loads((tmp_path / "out" / "evt" / copy_mod.STATE_NAME).read_text())
    assert len(data["files"]) == 30


def test_export_estimate_matches_actual(tmp_path: Path):
    src_dir = tmp_path / "card"
    jpg = make_jpeg(src_dir / "IMG_0001.JPG")
    raw = src_dir / "IMG_0001.ARW"
    raw.write_bytes(b"sony-raw-bytes" * 10)
    photos = [_photo("IMG_0001.ARW", 5, raw=str(raw), jpeg=str(jpg), make="Sony", model="ILCE-7M2")]
    est = estimate_export(photos, min_rating=3, kinds="both", resolve_mode="auto")
    assert est["photos"] == 1
    assert est["files_by_kind"] == {"raw": 1, "jpeg": 1, "tiff": 1}
    assert est["source_bytes"] == raw.stat().st_size + jpg.stat().st_size
    assert est["tiff_count"] == 1 and est["tiff_estimated_bytes"] > 0


def test_export_resume_after_interrupt_matches_uninterrupted(tmp_path: Path, monkeypatch):
    src_dir = tmp_path / "card"
    photos = []
    for i in range(4):
        jpg = make_jpeg(src_dir / f"IMG_000{i}.JPG", color=(i * 50, 120, 90))
        photos.append(_photo(f"IMG_000{i}.JPG", 4, jpeg=str(jpg)))

    # Reference: uninterrupted export.
    ref = tmp_path / "ref"
    run_export(photos, ref, "evt", min_rating=3, kinds="jpeg", resolve_mode="never")

    # Interrupted: fail copies after the 2nd.
    dest = tmp_path / "out"
    import shotsift.export.copy as copy_mod

    real_copy2 = copy_mod.shutil.copy2
    count = {"n": 0}

    def flaky(src, dst):
        count["n"] += 1
        if count["n"] > 2:
            raise OSError("simulated interrupt")
        return real_copy2(src, dst)

    monkeypatch.setattr(copy_mod.shutil, "copy2", flaky)
    first = run_export(photos, dest, "evt", min_rating=3, kinds="jpeg", resolve_mode="never")
    assert first["exported"] == 2 and len(first["failures"]) == 2
    first_files = sorted(p.name for p in (dest / "evt" / "4 stars").glob("*"))
    mtimes = {n: (dest / "evt" / "4 stars" / n).stat().st_mtime_ns for n in first_files}

    monkeypatch.setattr(copy_mod.shutil, "copy2", real_copy2)
    second = run_export(photos, dest, "evt", min_rating=3, kinds="jpeg", resolve_mode="never")
    assert second["failures"] == [] and second["resumed"] == 2

    def tree(root: Path):
        return {
            str(p.relative_to(root)): p.read_bytes()
            for p in sorted(root.rglob("*"))
            if p.is_file() and p.name != "SHOTSIFT-EXPORT-STATE.json"
        }

    assert tree(dest / "evt") == tree(ref / "evt")
    # Resumed files were not recopied (mtime unchanged).
    for n, mt in mtimes.items():
        assert (dest / "evt" / "4 stars" / n).stat().st_mtime_ns == mt


def _store_with_scored(tmp_path: Path):
    folder = tmp_path / "card"
    make_jpeg(folder / "IMG_0001.JPG")
    make_jpeg(folder / "IMG_0002.JPG")
    store = SessionStore(tmp_path / "db.sqlite")
    sid = store.create_session(str(folder))
    from shotsift.core.metadata import PhotoMeta
    from shotsift.core.scoring import ScoredPhoto

    scored = []
    for i, keeper in [(1, 0.9), (2, 0.1)]:
        scored.append(
            ScoredPhoto(
                photo=Photo(
                    pid=f"IMG_000{i}.JPG",
                    folder=str(folder),
                    jpeg_path=str(folder / f"IMG_000{i}.JPG"),
                    name=f"IMG_000{i}",
                ),
                meta=PhotoMeta(source="pillow"),
                keeper_score=keeper,
                focus_score=keeper * 100,
            )
        )
    store.upsert_scored(sid, scored)
    return store, sid


def test_sort_modes_deterministic(tmp_path: Path):
    store, sid = _store_with_scored(tmp_path)
    asc, _ = store.page_photos(sid, sort="keeper_asc")
    desc, _ = store.page_photos(sid, sort="keeper_desc")
    cap, _ = store.page_photos(sid, sort="capture")
    assert [p["pid"] for p in asc] == ["IMG_0002.JPG", "IMG_0001.JPG"]
    assert [p["pid"] for p in desc] == ["IMG_0001.JPG", "IMG_0002.JPG"]
    assert [p["pid"] for p in cap] == ["IMG_0001.JPG", "IMG_0002.JPG"]
    store.close()


def test_history_undo_redo_and_new_action_clears_redo(tmp_path: Path):
    store, sid = _store_with_scored(tmp_path)
    store.apply_action(sid, ["IMG_0001.JPG"], "rate", 5)
    store.apply_action(sid, ["IMG_0002.JPG"], "reject")
    hist = store.history(sid)
    assert [h["action"] for h in hist] == ["reject", "rate"]
    store.undo(sid)
    assert store.get_photo(sid, "IMG_0002.JPG")["rejected"] is False
    redone = store.redo(sid)
    assert redone and store.get_photo(sid, "IMG_0002.JPG")["rejected"] is True
    store.undo(sid)
    store.apply_action(sid, ["IMG_0002.JPG"], "rate", 1)  # new action clears redo
    assert store.redo(sid) == []
    assert store.get_photo(sid, "IMG_0002.JPG")["rating"] == 1
    store.close()


def test_resume_state_persists_and_migrates(tmp_path: Path):
    # Old-schema DB (no state columns) must migrate in place.
    db = tmp_path / "old.db"
    conn = sqlite3.connect(str(db))
    conn.execute(
        "CREATE TABLE sessions (id INTEGER PRIMARY KEY AUTOINCREMENT, folder TEXT NOT NULL UNIQUE,"
        " status TEXT NOT NULL DEFAULT 'new', phase TEXT NOT NULL DEFAULT '',"
        " done INTEGER NOT NULL DEFAULT 0, total INTEGER NOT NULL DEFAULT 0,"
        " error TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL, updated_at TEXT NOT NULL)"
    )
    conn.commit()
    conn.close()
    store = SessionStore(db)
    folder = tmp_path / "card"
    folder.mkdir()
    sid = store.create_session(str(folder))
    store.set_state(sid, "IMG_0001.JPG", "loupe", ["IMG_0001.JPG", "IMG_0002.JPG"])
    store.close()
    reopened = SessionStore(db)
    state = reopened.get_session(sid)
    assert state["current_pid"] == "IMG_0001.JPG" and state["view"] == "loupe"
    assert state["selected_pids"] == ["IMG_0001.JPG", "IMG_0002.JPG"]
    reopened.close()


def test_cache_stats_and_clear_only_derivatives(tmp_path: Path):
    jpg = make_jpeg(tmp_path / "card" / "IMG_0001.JPG", texture=True)
    cache = DerivativeCache(tmp_path / "cache")
    thumb = cache.get(jpg, 400)
    assert thumb is not None
    stats = cache.stats()
    assert stats["thumbs"]["files"] == 1 and stats["thumbs"]["bytes"] == thumb.stat().st_size
    result = cache.clear("thumbs")
    assert result["cleared"]["thumbs"]["files"] == 1
    assert cache.stats()["thumbs"]["files"] == 0
    assert jpg.exists()  # original untouched (V22)
