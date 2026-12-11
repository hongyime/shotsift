"""Branch coverage for CLI, paths, vision, tiff (mocked rawpy), filenames, XMP."""

import sys
from pathlib import Path

import numpy as np
import pytest


def test_cli_helpers_and_main(monkeypatch, tmp_path: Path):
    monkeypatch.setenv("SHOTSIFT_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("SHOTSIFT_CACHE_DIR", str(tmp_path / "cache"))
    from shotsift import cli

    sock, bound = cli._bind_port(8123)
    try:
        assert bound == 8123
    finally:
        sock.close()
    sock, bound = cli._bind_port(0)
    try:
        assert bound > 0
    finally:
        sock.close()
    args = cli.build_parser().parse_args(["--folder", "/tmp/x", "--no-browser"])
    assert args.folder == "/tmp/x" and args.no_browser and args.port is None

    captured = {}

    def fake_run(app, fd=None, log_level=None, **_kw):
        captured.update(fd=fd, token=app.state.settings.token)
        if fd is not None:
            import os

            os.close(fd)

    import uvicorn

    monkeypatch.setattr(uvicorn, "run", fake_run)
    assert cli.main(["--no-browser", "--port", "0"]) == 0
    assert captured["fd"] is not None and captured["token"]


def test_main_module_imports():
    import shotsift.__main__ as m  # noqa: F401 - import covers module body minus guard

    assert m.main is not None


def test_paths_env_and_linux_defaults(monkeypatch, tmp_path: Path):
    monkeypatch.setenv("SHOTSIFT_DATA_DIR", str(tmp_path / "d"))
    monkeypatch.setenv("SHOTSIFT_CACHE_DIR", str(tmp_path / "c"))
    from shotsift.library.paths import cache_dir, data_dir

    assert data_dir() == tmp_path / "d"
    assert cache_dir() == tmp_path / "c"
    monkeypatch.delenv("SHOTSIFT_DATA_DIR")
    monkeypatch.delenv("SHOTSIFT_CACHE_DIR")
    monkeypatch.delenv("XDG_CACHE_HOME", raising=False)
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))  # Path.home() on Windows uses this
    assert data_dir() == tmp_path / ".local" / "share" / "shotsift"
    assert cache_dir() == tmp_path / ".cache" / "shotsift"
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path / "xdg"))
    assert cache_dir() == tmp_path / "xdg" / "shotsift"


def test_unique_path_shared_helper(tmp_path: Path):
    from shotsift.library.filenames import unique_path

    dest = tmp_path / "IMG_0001.JPG"
    assert unique_path(dest) == dest
    dest.write_bytes(b"x")
    assert unique_path(dest).name == "IMG_0001-2.JPG"
    taken: set[Path] = set()
    first = unique_path(tmp_path / "new.jpg", taken)
    assert first in taken
    assert unique_path(tmp_path / "new.jpg", taken).name == "new-2.jpg"


def test_filenames_and_xmp():
    from shotsift.export.xmp import label_for, render_xmp
    from shotsift.library.filenames import display_name, safe_filename

    assert display_name("../../etc/passwd") == "passwd"
    assert display_name("") == "file"
    assert display_name("...") == "file"
    assert safe_filename("../evil/name?.jpg") == "name_.jpg"
    long_name = safe_filename("a" * 200 + ".jpg")
    assert len(long_name) <= 120 and long_name.endswith(".jpg")
    assert safe_filename("x" * 200) == "x" * 120
    assert safe_filename("...") == "file"
    for stars, label in [(5, "Red"), (4, "Yellow"), (3, "Green"), (2, "Blue"), (1, "Purple"), (0, "None")]:
        assert label_for(stars) == label
    xmp = render_xmp(3, caption="<b>", keywords=["k&1"])
    assert 'xmp:Rating="3"' in xmp and "k&amp;1" in xmp and "&lt;b&gt;" in xmp


def test_tiff_mocked_rawpy_and_missing(monkeypatch, tmp_path: Path):
    import types

    from shotsift.export.tiff import TiffError, make_tiff, tiff_estimate_bytes

    fake = types.ModuleType("rawpy")

    class ColorSpace:
        sRGB = "srgb"

    class FakeRaw:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def postprocess(self, **kw):
            assert kw["output_bps"] == 16 and kw["use_camera_wb"] is True
            return np.full((6, 8, 3), 40000, dtype=np.uint16)

    fake.ColorSpace = ColorSpace
    fake.imread = lambda p: FakeRaw()
    monkeypatch.setitem(sys.modules, "rawpy", fake)
    out = make_tiff("whatever.cr2", tmp_path / "x.tiff")
    assert out.exists() and out.stat().st_size > 0
    assert tiff_estimate_bytes(tmp_path / "missing.cr2") >= 70_000_000

    monkeypatch.setitem(sys.modules, "rawpy", None)
    with pytest.raises(TiffError):
        make_tiff("x.cr2", tmp_path / "y.tiff")


def test_vision_detector_and_blink_helpers():
    import shotsift.core.vision as vision

    detector = vision.FaceDetector()
    blank = np.zeros((200, 300, 3), dtype=np.uint8)
    assert detector.detect(blank) == []
    assert vision._likely_blink(np.zeros((0, 0), dtype=np.uint8)) is False
    assert vision._likely_blink(np.zeros((10, 10), dtype=np.uint8)) is True  # no edges -> blink
    fr = vision.FaceResult(box=(0, 0, 1, 1))
    assert fr.eyes_open and fr.confidence == 0.0


def test_metadata_edge_branches(tmp_path: Path):
    from shotsift.core.metadata import MetadataReader, _parse_dt

    assert _parse_dt("") == (None, 0.0)
    assert _parse_dt("garbage") == (None, 0.0)
    dt, sub = _parse_dt("2026:05:01 10:00:00.250")
    assert dt is not None and abs(sub - 0.25) < 1e-9
    meta = MetadataReader().read(tmp_path / "missing_IMG_0009.jpg")
    assert meta.captured_at is None and meta.sequence == 9


def test_preview_orientation_transpose(tmp_path: Path):
    from PIL import Image

    from shotsift.core.preview import preview_image

    p = tmp_path / "rot.jpg"
    img = Image.new("RGB", (100, 50), (200, 0, 0))
    exif = img.getexif()
    exif[274] = 6  # Orientation: rotate 90 CW
    img.save(p, "JPEG", exif=exif.tobytes())
    out = preview_image(p, max_px=500)
    assert out is not None
    assert out.size == (50, 100)  # transposed


def test_pipeline_process_pool(tmp_path: Path):
    from shotsift.core.discover import discover
    from shotsift.core.pipeline import score_photos
    from tests.helpers import make_jpeg

    folder = tmp_path / "pool"
    for i in range(6):
        make_jpeg(folder / f"IMG_000{i}.JPG", texture=True, color=(i * 30, 100, 150))
    seen = []
    result = score_photos(
        discover(folder), workers=2, use_pool=True, progress=lambda p, d, t: seen.append((p, d, t))
    )
    assert result.summary()["scored_count"] == 6
    assert seen and seen[-1] == ("done", 6, 6)


def test_v27_pool_scan_survives_broken_photo(tmp_path: Path):
    from shotsift.core.discover import discover
    from shotsift.core.pipeline import score_photos
    from tests.helpers import make_jpeg

    folder = tmp_path / "poolbad"
    for i in range(5):
        make_jpeg(folder / f"IMG_000{i}.JPG", texture=True, color=(i * 30, 100, 150))
    (folder / "BROKEN.JPG").write_bytes(b"not a jpeg")
    result = score_photos(discover(folder), workers=2, use_pool=True)
    by_pid = {s.pid: s for s in result.scored}
    assert result.summary()["scored_count"] == 6
    assert by_pid["BROKEN"].preview_ok is False
    assert all(s.preview_ok for pid, s in by_pid.items() if pid != "BROKEN")


def test_discover_duplicate_kind_becomes_own_photo(tmp_path: Path):
    from shotsift.core.discover import discover
    from tests.helpers import make_jpeg

    make_jpeg(tmp_path / "IMG_0001.JPG")
    make_jpeg(tmp_path / "IMG_0001.JPEG")
    photos = discover(tmp_path)
    assert len(photos) == 2  # second same-kind file never dropped (V3)
