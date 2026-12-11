"""T18-T20: export engine (V5/C4), Resolve TIFF rules (V10), single-source docs (V9)."""

from pathlib import Path

from shotsift.export.copy import run_export, select_photos
from shotsift.export.docs import EXPORT_DOCS_BLOCK, export_docs_text
from shotsift.export.resolve_support import is_supported, load_table
from tests.helpers import make_jpeg


def _photo(pid, rating=4, raw=None, jpeg=None, rejected=False, make="Canon", model="EOS R5"):
    return {
        "pid": pid,
        "name": pid.rsplit(".", 1)[0],
        "kind": "RAW+JPG" if raw and jpeg else "JPG",
        "rating": rating,
        "rejected": rejected,
        "ai_hint": "Best",
        "captured_at": "2026-05-01T10:00:00",
        "make": make,
        "model": model,
        "raw_path": raw,
        "jpeg_path": jpeg,
        "other_path": None,
        "primary_path": raw or jpeg or "",
    }


def test_select_respects_min_rating_and_rejects():
    photos = [_photo("a", 5), _photo("b", 2), _photo("c", 4, rejected=True)]
    assert [p["pid"] for p in select_photos(photos, 3)] == ["a"]


def test_resolve_support_table():
    table = load_table()
    assert is_supported("Canon", "EOS R5", ".CR3", table)
    assert is_supported("Nikon", "Z 9", ".NEF", table)
    assert not is_supported("Sony", "ILCE-7M2", ".ARW", table)  # older body: TIFF path
    assert is_supported("Sony", "ILCE-7M4", ".ARW", table)  # newer body: native
    assert not is_supported("BrandNew", "X-1", ".XRAW", table)  # unknown -> unsupported


def test_run_export_layout_manifest_and_no_overwrite(tmp_path: Path):
    src_dir = tmp_path / "card"
    jpg1 = make_jpeg(src_dir / "IMG_0001.JPG")
    jpg2 = make_jpeg(src_dir / "IMG_0002.JPG")
    raw1 = src_dir / "IMG_0001.CR3"
    raw1.write_bytes(b"raw-one")
    photos = [
        _photo("IMG_0001.JPG", 5, raw=str(raw1), jpeg=str(jpg1)),
        _photo("IMG_0002.JPG", 4, jpeg=str(jpg2)),
        _photo("low.jpg", 1, jpeg=str(jpg2)),
    ]
    dest = tmp_path / "exports"
    result = run_export(photos, dest, "My Event", min_rating=3, kinds="both", resolve_mode="never")
    event = dest / "My_Event"
    assert (event / "5 stars" / "IMG_0001.CR3").exists()
    assert (event / "5 stars" / "IMG_0001.JPG").exists()
    assert (event / "4 stars" / "IMG_0002.JPG").exists()
    assert not (event / "1 star").exists()
    manifest = (event / "manifest.csv").read_text()
    assert "IMG_0001.CR3" in manifest and "raw" in manifest
    assert (event / "SHOTSIFT-EXPORT.txt").exists()
    assert result["failures"] == []

    # Second export into same dest: resumable (V20) — verified files are
    # skipped, tree identical, nothing overwritten and no "-2" copies of ours.
    before = (event / "5 stars" / "IMG_0001.JPG").read_bytes()
    again = run_export(photos, dest, "My Event", min_rating=3, kinds="both", resolve_mode="never")
    assert (event / "5 stars" / "IMG_0001.JPG").read_bytes() == before
    assert not (event / "5 stars" / "IMG_0001-2.JPG").exists()
    assert again["resumed"] >= 2


def test_export_tiff_for_resolve_unsupported(tmp_path: Path, monkeypatch):
    import shotsift.export.copy as copy_mod

    calls = []

    def fake_tiff(src, dst):
        calls.append((str(src), str(dst)))
        Path(dst).parent.mkdir(parents=True, exist_ok=True)
        Path(dst).write_bytes(b"fake-tiff")
        return Path(dst)

    monkeypatch.setattr(copy_mod, "make_tiff", fake_tiff)
    src_dir = tmp_path / "card"
    raw = src_dir / "DSC0001.ARW"
    raw.parent.mkdir(parents=True)
    raw.write_bytes(b"sony-raw")
    photo = _photo("DSC0001.ARW", 5, raw=str(raw), make="Sony", model="ILCE-7M2")
    dest = tmp_path / "out"
    result = run_export([photo], dest, "evt", min_rating=3, kinds="raw", resolve_mode="auto")
    assert len(calls) == 1
    assert (dest / "evt" / "_resolve_tiff" / "5 stars" / "DSC0001.tiff").exists()
    assert result["failures"] == []


def test_v49_support_table_loaded_once(monkeypatch):
    import tomllib

    import shotsift.export.resolve_support as rs

    rs._TABLE_CACHE.clear()
    loads = []
    real_load = tomllib.load

    def counting(fh):
        loads.append(1)
        return real_load(fh)

    monkeypatch.setattr(tomllib, "load", counting)
    assert rs.is_supported("Sony", "ILCE-7M2", ".ARW") is False
    assert rs.is_supported("Canon", "EOS R5", ".CR3") is True
    assert rs.load_table() is rs.load_table()
    assert len(loads) == 1


def test_docs_single_source(tmp_path: Path):
    # V9: API text / folder txt / README all contain the canonical block.
    text = export_docs_text("both")
    assert EXPORT_DOCS_BLOCK in text
    readme = Path("README.md").read_text(encoding="utf-8")  # cp1252 default on Windows would mangle it
    assert EXPORT_DOCS_BLOCK in readme
    # Written into an export folder verbatim (minus the kind note line).
    src_dir = tmp_path / "card"
    jpg = make_jpeg(src_dir / "IMG_0001.JPG")
    run_export(
        [_photo("IMG_0001.JPG", 5, jpeg=str(jpg))],
        tmp_path / "out",
        "evt",
        min_rating=3,
        kinds="jpeg",
        resolve_mode="never",
    )
    folder_txt = (tmp_path / "out" / "evt" / "SHOTSIFT-EXPORT.txt").read_text(encoding="utf-8")
    assert EXPORT_DOCS_BLOCK in folder_txt


def test_v24_truncated_tiff_is_regenerated_not_resumed(tmp_path: Path, monkeypatch):
    import shotsift.export.copy as copy_mod

    calls = []

    def fake_tiff(src, dst):
        calls.append(dst)
        Path(dst).parent.mkdir(parents=True, exist_ok=True)
        Path(dst).write_bytes(b"fake-tiff")
        return Path(dst)

    monkeypatch.setattr(copy_mod, "make_tiff", fake_tiff)
    src_dir = tmp_path / "card"
    raw = src_dir / "DSC0001.ARW"
    raw.parent.mkdir(parents=True)
    raw.write_bytes(b"sony-raw")
    photo = _photo("DSC0001.ARW", 5, raw=str(raw), make="Sony", model="ILCE-7M2")
    dest = tmp_path / "out"
    run_export([photo], dest, "evt", min_rating=3, kinds="raw", resolve_mode="auto")
    tiff = dest / "evt" / "_resolve_tiff" / "5 stars" / "DSC0001.tiff"
    assert tiff.read_bytes() == b"fake-tiff"
    tiff.write_bytes(b"x")  # crashed/interrupted write
    run_export([photo], dest, "evt", min_rating=3, kinds="raw", resolve_mode="auto")
    assert len(calls) == 2
    assert tiff.read_bytes() == b"fake-tiff"


def test_v24_rating_change_refiles_photo_and_manifest(tmp_path: Path):
    src_dir = tmp_path / "card"
    jpg = make_jpeg(src_dir / "IMG_0001.JPG")
    dest = tmp_path / "out"
    run_export([_photo("IMG_0001.JPG", 5, jpeg=str(jpg))], dest, "evt", min_rating=3, kinds="jpeg", resolve_mode="never")
    run_export([_photo("IMG_0001.JPG", 3, jpeg=str(jpg))], dest, "evt", min_rating=3, kinds="jpeg", resolve_mode="never")
    event = dest / "evt"
    assert (event / "3 stars" / "IMG_0001.JPG").exists()
    assert not (event / "5 stars" / "IMG_0001.JPG").exists()
    manifest = (event / "manifest.csv").read_text()
    assert "IMG_0001.JPG,jpeg,3" in manifest and ",3 stars" in manifest


def test_v25_failed_copy_leaves_no_partial_file(tmp_path: Path, monkeypatch):
    import shotsift.export.copy as copy_mod

    def short_copy(src, dst):
        Path(dst).write_bytes(b"part")
        return False

    monkeypatch.setattr(copy_mod, "_copy_verified", short_copy)
    src_dir = tmp_path / "card"
    jpg = make_jpeg(src_dir / "IMG_0001.JPG")
    dest = tmp_path / "out"
    result = run_export([_photo("IMG_0001.JPG", 5, jpeg=str(jpg))], dest, "evt", min_rating=3, kinds="jpeg", resolve_mode="never")
    assert result["failures"]
    assert list((dest / "evt").rglob("IMG_0001.JPG")) == []


def test_v25_failed_tiff_leaves_no_partial_file(tmp_path: Path, monkeypatch):
    import shotsift.export.copy as copy_mod
    from shotsift.export.tiff import TiffError

    def bad_tiff(src, dst):
        Path(dst).parent.mkdir(parents=True, exist_ok=True)
        Path(dst).write_bytes(b"part")
        raise TiffError("boom")

    monkeypatch.setattr(copy_mod, "make_tiff", bad_tiff)
    src_dir = tmp_path / "card"
    raw = src_dir / "DSC0001.ARW"
    raw.parent.mkdir(parents=True)
    raw.write_bytes(b"sony-raw")
    photo = _photo("DSC0001.ARW", 5, raw=str(raw), make="Sony", model="ILCE-7M2")
    dest = tmp_path / "out"
    result = run_export([photo], dest, "evt", min_rating=3, kinds="raw", resolve_mode="auto")
    assert any("TIFF failed" in f["error"] for f in result["failures"])
    assert list((dest / "evt").rglob("*.tiff")) == []


def test_export_foreign_file_still_never_overwritten(tmp_path: Path):
    # V5/V20: a foreign pre-existing file (not in export state) keeps its name;
    # our copy suffixes instead of overwriting it.
    src_dir = tmp_path / "card"
    jpg = make_jpeg(src_dir / "IMG_0001.JPG")
    dest = tmp_path / "exports"
    event = dest / "evt"
    (event / "5 stars").mkdir(parents=True)
    (event / "5 stars" / "IMG_0001.JPG").write_bytes(b"foreign")
    run_export(
        [_photo("IMG_0001.JPG", 5, jpeg=str(jpg))],
        dest,
        "evt",
        min_rating=3,
        kinds="jpeg",
        resolve_mode="never",
    )
    assert (event / "5 stars" / "IMG_0001.JPG").read_bytes() == b"foreign"
    assert (event / "5 stars" / "IMG_0001-2.JPG").exists()
