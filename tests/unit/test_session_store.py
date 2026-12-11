"""T8/T11: session store — V7 persistence, V6 actions/undo/accept-ai, cache invalidation."""

from pathlib import Path

from shotsift.core.discover import Photo
from shotsift.core.metadata import PhotoMeta
from shotsift.core.scoring import ScoredPhoto
from shotsift.library.cache import DerivativeCache
from shotsift.library.session import SessionStore
from tests.helpers import make_jpeg


def _store_with_photo(tmp_path: Path) -> tuple[SessionStore, int, str]:
    folder = tmp_path / "card"
    jpg = make_jpeg(folder / "IMG_0001.JPG", texture=True)
    store = SessionStore(tmp_path / "data" / "shotsift.db")
    sid = store.create_session(str(folder))
    scored = ScoredPhoto(
        photo=Photo(pid="IMG_0001.JPG", folder=str(folder), jpeg_path=str(jpg), name="IMG_0001"),
        meta=PhotoMeta(make="Canon", model="EOS R5", source="pillow"),
        ai_best=True,
        suggested_stars=4,
        ai_hint="Best",
        keeper_score=0.9,
        focus_score=300,
    )
    store.upsert_scored(sid, [scored])
    return store, sid, "IMG_0001.JPG"


def test_v7_ratings_survive_restart_and_reopen(tmp_path: Path):
    store, sid, pid = _store_with_photo(tmp_path)
    store.apply_action(sid, [pid], "rate", 5)
    db = tmp_path / "data" / "shotsift.db"
    store.close()

    reopened = SessionStore(db)
    assert reopened.create_session(str(tmp_path / "card")) == sid  # same folder -> same session
    photo = reopened.get_photo(sid, pid)
    assert photo["rating"] == 5
    # Re-scanning (upsert) preserves the user's rating (V7), updates scores.
    scored = ScoredPhoto(
        photo=Photo(pid=pid, folder=str(tmp_path / "card"), jpeg_path=photo["jpeg_path"], name="IMG_0001"),
        meta=PhotoMeta(source="pillow"),
        focus_score=10,
        ai_hint="Soft",
    )
    reopened.upsert_scored(sid, [scored])
    photo = reopened.get_photo(sid, pid)
    assert photo["rating"] == 5 and photo["ai_hint"] == "Soft"
    reopened.close()


def test_v6_scoring_and_suggest_never_set_rating(tmp_path: Path):
    store, sid, pid = _store_with_photo(tmp_path)
    assert store.get_photo(sid, pid)["rating"] is None
    # Only an explicit user action or accept-ai sets rating.
    applied = store.accept_ai(sid)
    assert applied and applied[0]["rating"] == 4
    store.undo(sid)
    assert store.get_photo(sid, pid)["rating"] is None
    store.apply_action(sid, [pid], "rate", 2)
    assert store.get_photo(sid, pid)["rating"] == 2
    store.undo(sid)
    assert store.get_photo(sid, pid)["rating"] is None
    store.close()


def test_reject_and_clear_actions(tmp_path: Path):
    store, sid, pid = _store_with_photo(tmp_path)
    store.apply_action(sid, [pid], "reject")
    assert store.get_photo(sid, pid)["rejected"] is True
    store.apply_action(sid, [pid], "clear")
    photo = store.get_photo(sid, pid)
    assert photo["rating"] is None and photo["rejected"] is False
    store.close()


def test_cache_invalidates_on_change(tmp_path: Path):
    jpg = make_jpeg(tmp_path / "a.jpg", color=(255, 0, 0))
    cache = DerivativeCache(tmp_path / "cache")
    first = cache.get(jpg, 400)
    assert first is not None and first.exists()
    assert cache.get(jpg, 400) == first  # cached
    # Change the file (size + mtime): new key -> regenerated derivative.
    make_jpeg(jpg, color=(0, 0, 255), size=(800, 600))
    second = cache.get(jpg, 400)
    assert second is not None and second != first
    assert second.read_bytes() != first.read_bytes()


def test_v37_cache_key_uses_mtime_ns(tmp_path: Path):
    # Audit A14: same-size replacement within one second kept the stale thumb.
    import os

    jpg = make_jpeg(tmp_path / "a.jpg", color=(255, 0, 0))
    cache = DerivativeCache(tmp_path / "cache")
    first = cache.get(jpg, 400)
    assert first is not None and first.exists()
    st = jpg.stat()
    make_jpeg(jpg, color=(0, 0, 255))  # same size, different pixels
    same_second_ns = int(st.st_mtime) * 1_000_000_000 + 123_456_789
    os.utime(jpg, ns=(same_second_ns, same_second_ns))
    assert jpg.stat().st_size == st.st_size and int(jpg.stat().st_mtime) == int(st.st_mtime)
    second = cache.get(jpg, 400)
    assert second is not None and second != first
    assert second.read_bytes() != first.read_bytes()


def test_v37_concurrent_gets_never_observe_partial(tmp_path: Path, monkeypatch):
    import threading

    import shotsift.library.cache as cache_mod

    jpg = make_jpeg(tmp_path / "a.jpg", texture=True)
    payload = b"x" * 2_000_000

    def slow_preview(source, max_px=2048, orientation=None):
        threading.Event().wait(0.05)
        return payload

    monkeypatch.setattr(cache_mod, "preview_jpeg_bytes", slow_preview)
    cache = DerivativeCache(tmp_path / "cache")
    dest = cache._path(jpg, 400, "thumbs")
    stop = threading.Event()
    torn: list[bytes] = []

    def reader():
        while not stop.is_set():
            if dest.exists():
                data = dest.read_bytes()
                if data != payload:
                    torn.append(data)

    rt = threading.Thread(target=reader, daemon=True)
    rt.start()
    threads = [threading.Thread(target=cache.get, args=(jpg, 400)) for _ in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=30)
    stop.set()
    rt.join(timeout=5)
    assert torn == []
    assert dest.read_bytes() == payload
    assert list(dest.parent.glob("*.tmp")) == []


def test_v26_invalid_rate_preserves_redo_and_photos(tmp_path: Path):
    # Audit B4: an invalid value raised after the redo-clearing DELETE; the
    # pending delete then committed on the next unrelated write.
    import pytest

    store, sid, pid = _store_with_photo(tmp_path)
    store.apply_action(sid, [pid], "rate", 5)
    store.undo(sid)
    assert store.get_photo(sid, pid)["rating"] is None
    with pytest.raises(ValueError):
        store.apply_action(sid, [pid], "rate", 9)
    store.set_progress(sid, "done", "done", 1, 1)  # unrelated commit must not persist the wipe
    assert store.get_photo(sid, pid)["rating"] is None
    redone = store.redo(sid)
    assert redone and store.get_photo(sid, pid)["rating"] == 5
    store.close()


def test_v26_duplicate_pid_one_undo_restores_original(tmp_path: Path):
    # Audit B4: [pid, pid] wrote two action rows; undo oldest-first ended on
    # the intermediate state (rating stayed 5).
    store, sid, pid = _store_with_photo(tmp_path)
    store.apply_action(sid, [pid, pid], "rate", 5)
    assert store.get_photo(sid, pid)["rating"] == 5
    store.undo(sid)
    photo = store.get_photo(sid, pid)
    assert photo["rating"] is None and photo["rejected"] is False
    store.close()


def test_v28_prune_missing_removes_photo_actions_and_state(tmp_path: Path):
    folder = tmp_path / "card"
    jpg1 = make_jpeg(folder / "IMG_0001.JPG", texture=True)
    jpg2 = make_jpeg(folder / "IMG_0002.JPG", texture=True)
    store = SessionStore(tmp_path / "db.sqlite")
    sid = store.create_session(str(folder))
    store.upsert_scored(
        sid,
        [
            ScoredPhoto(
                photo=Photo(pid=p, folder=str(folder), jpeg_path=str(j), name=p[:-4]),
                meta=PhotoMeta(source="pillow"),
            )
            for p, j in (("IMG_0001", jpg1), ("IMG_0002", jpg2))
        ],
    )
    store.apply_action(sid, ["IMG_0001"], "rate", 5)
    store.apply_action(sid, ["IMG_0002"], "rate", 3)
    store.set_state(sid, "IMG_0001", "loupe", ["IMG_0001", "IMG_0002"])
    pruned = store.prune_missing(sid, {"IMG_0002"})
    assert pruned == 1
    assert store.get_photo(sid, "IMG_0001") is None
    assert store.get_photo(sid, "IMG_0002")["rating"] == 3
    assert [b["count"] for b in store.history(sid)] == [1]  # IMG_0001's action row gone
    state = store.get_session(sid)
    assert state["current_pid"] == "" and state["selected_pids"] == ["IMG_0002"]
    store.close()


def test_dhash_high_bit_roundtrips(tmp_path: Path):
    # Regression (found on deploy): dhash >= 2**63 overflowed SQLite INTEGER.
    store = SessionStore(tmp_path / "db.sqlite")
    sid = store.create_session(str(tmp_path))
    big = (1 << 63) + 0x12345
    scored = ScoredPhoto(
        photo=Photo(pid="x.jpg", folder=str(tmp_path), jpeg_path=str(tmp_path / "x.jpg"), name="x"),
        meta=PhotoMeta(source="pillow"),
        dhash=big,
    )
    store.upsert_scored(sid, [scored])
    assert store.get_photo(sid, "x.jpg")["dhash"] == big
    store.close()
