"""File-safety (SPEC T17/acceptance): Finish/Restore never delete, pairs together (V1/V2)."""

from pathlib import Path

import pytest

from shotsift.core.discover import discover
from shotsift.library.moves import MovesError, finish, restore
from shotsift.library.session import SessionStore
from tests.helpers import sha256_listing, write_pair


def _setup(tmp_path: Path):
    folder = tmp_path / "DCIM" / "100CANON"
    write_pair(folder, "IMG_0001")
    write_pair(folder, "IMG_0002")
    store = SessionStore(tmp_path / "db.sqlite")
    sid = store.create_session(str(tmp_path))
    photos = []
    for p in discover(tmp_path / "DCIM"):
        row = {
            "pid": p.pid,
            "folder": p.folder,
            "name": p.name,
            "kind": p.kind,
            "raw_path": p.raw_path,
            "jpeg_path": p.jpeg_path,
            "other_path": p.other_path,
            "primary_path": p.primary_path,
            "paths": p.paths,
            "rejected": p.name == "IMG_0001",
            "moved": False,
            "rating": None,
        }
        photos.append(row)
    return store, sid, photos, tmp_path / "DCIM"


def test_finish_moves_pair_together_and_writes_manifest(tmp_path: Path):
    store, sid, photos, dcim = _setup(tmp_path)
    result = finish(store, sid, photos)
    rejected_dir = dcim / "100CANON" / "_rejected"
    assert (rejected_dir / "IMG_0001.CR3").exists()
    assert (rejected_dir / "IMG_0001.JPG").exists()
    assert not (dcim / "100CANON" / "IMG_0001.CR3").exists()
    assert (dcim / "100CANON" / "IMG_0002.CR3").exists()  # untouched
    txt = (rejected_dir / "SHOTSIFT-REJECTED.txt").read_text()
    assert "IMG_0001.CR3" in txt
    assert result["moved_files"] == 2
    store.close()


def test_restore_round_trip_byte_identical_and_idempotent(tmp_path: Path):
    store, sid, photos, dcim = _setup(tmp_path)
    before = sha256_listing(dcim)
    finish(store, sid, photos)
    first = restore(store, sid)
    assert first["restored_files"] == 2
    after = sha256_listing(dcim)
    # Same photo files back in place with identical bytes (the manifest txt remains).
    for rel, digest in before.items():
        assert after[rel] == digest, rel
    second = restore(store, sid)
    assert second["restored_files"] == 0  # idempotent
    store.close()


def test_finish_name_clash_suffixes_never_overwrites(tmp_path: Path):
    store, sid, photos, dcim = _setup(tmp_path)
    rejected_dir = dcim / "100CANON" / "_rejected"
    rejected_dir.mkdir(parents=True)
    sentinel = rejected_dir / "IMG_0001.JPG"
    sentinel.write_bytes(b"pre-existing")
    finish(store, sid, photos)
    assert sentinel.read_bytes() == b"pre-existing"
    assert (rejected_dir / "IMG_0001-2.JPG").exists()
    assert (rejected_dir / "IMG_0001.CR3").exists()
    store.close()


def _setup_db(tmp_path: Path):
    from shotsift.core.metadata import PhotoMeta
    from shotsift.core.scoring import ScoredPhoto

    folder = tmp_path / "DCIM" / "100CANON"
    write_pair(folder, "IMG_0001")
    write_pair(folder, "IMG_0002")
    store = SessionStore(tmp_path / "db.sqlite")
    sid = store.create_session(str(tmp_path / "DCIM"))
    store.upsert_scored(
        sid,
        [
            ScoredPhoto(photo=p, meta=PhotoMeta(source="pillow"))
            for p in discover(tmp_path / "DCIM")
        ],
    )
    pid = next(p["pid"] for p in store.all_photos(sid) if p["name"] == "IMG_0001")
    store.apply_action(sid, [pid], "reject")
    return store, sid, pid, folder


def test_v29_finish_missing_half_reports_error_and_retries(tmp_path: Path):
    store, sid, pid, dcim = _setup_db(tmp_path)
    (dcim / "IMG_0001.CR3").unlink()
    result = finish(store, sid, store.all_photos(sid))
    assert (dcim / "_rejected" / "IMG_0001.JPG").exists()
    assert [e["file"] for e in result["errors"]] == ["IMG_0001.CR3"]
    assert store.get_photo(sid, pid)["moved"] is False
    # RAW reappears (card reinserted/copied back): retry moves only it, JPG counts as already moved.
    (dcim / "IMG_0001.CR3").write_bytes(b"faux-raw")
    result2 = finish(store, sid, store.all_photos(sid))
    assert result2["errors"] == []
    assert (dcim / "_rejected" / "IMG_0001.CR3").exists()
    assert store.get_photo(sid, pid)["moved"] is True
    store.close()


def test_v29_finish_all_missing_never_marks_moved(tmp_path: Path):
    store, sid, pid, dcim = _setup_db(tmp_path)
    (dcim / "IMG_0001.CR3").unlink()
    (dcim / "IMG_0001.JPG").unlink()
    result = finish(store, sid, store.all_photos(sid))
    assert result["moved_files"] == 0
    assert len(result["errors"]) == 2
    assert store.get_photo(sid, pid)["moved"] is False
    assert store.pending_finish_moves(sid) == []
    store.close()


def test_v29_restore_missing_dest_stays_pending_and_retries(tmp_path: Path):
    store, sid, pid, dcim = _setup_db(tmp_path)
    finish(store, sid, store.all_photos(sid))
    (dcim / "_rejected" / "IMG_0001.JPG").unlink()
    result = restore(store, sid)
    assert [e["file"] for e in result["errors"]] == ["IMG_0001.JPG"]
    assert (dcim / "IMG_0001.CR3").exists()  # the other half restored
    pending = store.pending_finish_moves(sid)
    assert len(pending) == 1 and pending[0]["to_path"].endswith("IMG_0001.JPG")
    (dcim / "_rejected" / "IMG_0001.JPG").write_bytes(b"back")
    result2 = restore(store, sid)
    assert result2["errors"] == [] and result2["restored_files"] == 1
    assert store.pending_finish_moves(sid) == []
    store.close()


def test_finish_readonly_folder_errors_cleanly(tmp_path: Path, monkeypatch):
    store, sid, photos, dcim = _setup(tmp_path)
    before = sha256_listing(dcim)
    # Simulate read-only deterministically: chmod semantics differ on Windows,
    # where directory read-only bits are not enforced the same way.
    import shotsift.library.moves as moves_mod

    monkeypatch.setattr(moves_mod.os, "access", lambda p, mode: False)
    with pytest.raises(MovesError, match="read-only"):
        finish(store, sid, photos)
    assert sha256_listing(dcim) == before  # no half-move
    store.close()
