"""T2: formats, discovery, RAW+JPEG pairing (V2/V3/V11)."""

from pathlib import Path

from shotsift.core.discover import discover
from shotsift.core.formats import is_known_image, kind_for_ext, pair_key
from tests.helpers import make_jpeg, write_pair


def test_kind_tables():
    assert kind_for_ext(".CR3") == "raw"
    assert kind_for_ext(".arw") == "raw"
    assert kind_for_ext(".JPG") == "jpeg"
    assert kind_for_ext(".png") == "image"
    assert kind_for_ext(".txt") is None
    assert is_known_image("a.RAF")
    assert not is_known_image("notes.md")


def test_pair_key_windows_and_case():
    assert pair_key(r"C:\DCIM\IMG_1.CR3") == pair_key(r"c:\dcim\img_1.jpg")


def test_discover_pairs_and_singletons(tmp_path: Path):
    write_pair(tmp_path, "IMG_0001")
    make_jpeg(tmp_path / "IMG_0002.JPG")
    (tmp_path / "IMG_0003.CR3").write_bytes(b"raw-only")
    make_jpeg(tmp_path / "IMG_0004.png") if False else None
    from PIL import Image

    Image.new("RGB", (10, 10)).save(tmp_path / "IMG_0004.PNG")

    photos = discover(tmp_path)
    by_name = {p.name: p for p in photos}
    assert by_name["IMG_0001"].kind == "RAW+JPG"
    assert by_name["IMG_0001"].raw_path and by_name["IMG_0001"].jpeg_path
    assert by_name["IMG_0002"].kind == "JPG"
    assert by_name["IMG_0003"].kind == "RAW"
    assert by_name["IMG_0004"].kind == "IMG"
    assert len(photos) == 4


def test_discover_skips_rejected_hidden_and_unknown(tmp_path: Path):
    write_pair(tmp_path, "IMG_0001")
    rejected = tmp_path / "_rejected"
    rejected.mkdir()
    (rejected / "IMG_9999.CR3").write_bytes(b"x")
    (tmp_path / ".hidden.jpg").write_bytes(b"x")
    (tmp_path / "notes.txt").write_text("hi")
    sub = tmp_path / "DCIM" / "100CANON"
    write_pair(sub, "IMG_0002")

    photos = discover(tmp_path)
    names = {p.name for p in photos}
    assert names == {"IMG_0001", "IMG_0002"}  # DCIM recursion works, junk skipped


def test_v28_pid_is_stable_stem_across_pair_halves(tmp_path: Path):
    write_pair(tmp_path, "IMG_0001")
    pair_pid = discover(tmp_path)[0].pid
    assert pair_pid == "IMG_0001"
    (tmp_path / "IMG_0001.CR3").unlink()
    assert discover(tmp_path)[0].pid == pair_pid  # RAW gone, JPG keeps the pid (and its rating)


def test_v28_duplicate_kind_gets_suffixed_pid(tmp_path: Path):
    make_jpeg(tmp_path / "IMG_0002.JPG")
    make_jpeg(tmp_path / "IMG_0002.JPEG")
    assert {p.pid for p in discover(tmp_path)} == {"IMG_0002", "IMG_0002#2"}


def test_discover_case_insensitive_stem_pairing(tmp_path: Path):
    make_jpeg(tmp_path / "img_0007.jpg")
    (tmp_path / "IMG_0007.CR3").write_bytes(b"raw")
    photos = discover(tmp_path)
    assert len(photos) == 1 and photos[0].kind == "RAW+JPG"
