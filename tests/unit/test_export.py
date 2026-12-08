"""S3.1 — XMP export uses the effective (overridden) rating and safe names."""
from __future__ import annotations

import io
import json
import zipfile

from src.output import render_xmp
from src.web.export import build_export_zip
from src.web.store import FrameRecord, Job


def test_render_xmp_rating_label_and_escaping() -> None:
    body = render_xmp(4, caption='a " & <', keywords=["k<"])
    assert 'xmp:Rating="4"' in body
    assert 'xmp:Label="Yellow"' in body
    assert "a &quot; &amp; &lt;" in body
    assert "k&lt;" in body


def _job() -> Job:
    return Job(id="f" * 32, name="Gala", status="done", created_at="2026-12-06T00:00:00Z",
               updated_at="2026-12-06T00:00:00Z", upload_count=3, summary={"burst_count": 2})


def test_export_zip_contents() -> None:
    rows = [
        FrameRecord(id=1, original_name="a.jpg", stored_name="0000_a.jpg", star_rating=4, is_best=True),
        FrameRecord(id=2, original_name="a.jpg", stored_name="0001_a.jpg", star_rating=2,
                    override_rating=5),
        FrameRecord(id=3, original_name="b.png", stored_name="0002_b.png", star_rating=1,
                    override_rating=0),
    ]
    data = build_export_zip(_job(), rows)
    with zipfile.ZipFile(io.BytesIO(data)) as zf:
        names = zf.namelist()
        assert sorted(names) == ["a-2.jpg.xmp", "a.jpg.xmp", "b.png.xmp", "summary.json"]
        assert 'xmp:Rating="4"' in zf.read("a.jpg.xmp").decode()
        assert "shotsift-best" in zf.read("a.jpg.xmp").decode()
        assert 'xmp:Rating="5"' in zf.read("a-2.jpg.xmp").decode()
        assert 'xmp:Rating="0"' in zf.read("b.png.xmp").decode()
        summary = json.loads(zf.read("summary.json"))
        assert summary["job"]["name"] == "Gala"
        assert summary["effective_rating_counts"] == {"0": 1, "1": 0, "2": 0, "3": 0, "4": 1, "5": 1}


# --- S3.2 photo export for DaVinci Resolve (bins by rating + metadata CSV) -------------------

def _photo_rows(tmp_path):
    originals = tmp_path / "originals"
    originals.mkdir()
    specs = [  # id, original, stored, star, override, best
        (1, "a.jpg", "0000_a.jpg", 4, 5, True),
        (2, "b.jpg", "0001_b.jpg", 3, None, False),
        (3, "c.jpg", "0002_c.jpg", 2, None, False),
        (4, "a.jpg", "0003_a.jpg", 4, 0, False),
        (5, "d.jpg", "0004_d.jpg", 4, None, True),
    ]
    rows = []
    for fid, original, stored, star, override, best in specs:
        (originals / stored).write_bytes(f"photo-{fid}".encode())
        rows.append(FrameRecord(id=fid, original_name=original, stored_name=stored, star_rating=star,
                                override_rating=override, is_best=best, keeper_score=0.5, burst_id=fid))
    return originals, rows


def test_photo_export_bins_by_rating(tmp_path) -> None:
    from src.web.export import build_photo_export

    originals, rows = _photo_rows(tmp_path)
    dest = tmp_path / "out.zip"
    count = build_photo_export(_job(), rows, originals, dest, min_rating=3)
    assert count == 3
    with zipfile.ZipFile(dest) as zf:
        names = set(zf.namelist())
        assert names == {"Gala/5 stars/a.jpg", "Gala/4 stars/d.jpg", "Gala/3 stars/b.jpg",
                         "Gala/resolve_metadata.csv", "Gala/HOW-TO-IMPORT.txt"}
        assert zf.read("Gala/5 stars/a.jpg") == b"photo-1"
        photos = [i for i in zf.infolist() if i.filename.endswith(".jpg")]
        assert all(i.compress_type == zipfile.ZIP_STORED for i in photos)
        import csv
        rows_csv = list(csv.DictReader(io.StringIO(zf.read("Gala/resolve_metadata.csv").decode("utf-8"))))
        by_name = {r["File Name"]: r for r in rows_csv}
        assert set(by_name) == {"a.jpg", "b.jpg", "d.jpg"}
        assert "5 stars" in by_name["a.jpg"]["Keywords"]
        assert "best of burst" in by_name["a.jpg"]["Keywords"]
        assert "best of burst" not in by_name["b.jpg"]["Keywords"]
        assert "5/5" in by_name["a.jpg"]["Comments"]
        assert "Resolve" in zf.read("Gala/HOW-TO-IMPORT.txt").decode()


def test_photo_export_with_rejects_and_unique_names(tmp_path) -> None:
    from src.web.export import build_photo_export

    originals, rows = _photo_rows(tmp_path)
    dest = tmp_path / "out.zip"
    assert build_photo_export(_job(), rows, originals, dest, min_rating=0) == 5
    with zipfile.ZipFile(dest) as zf:
        names = zf.namelist()
        assert "Gala/Rejected/a-2.jpg" in names
        assert "Gala/2 stars/c.jpg" in names
        file_names = [n.rsplit("/", 1)[1] for n in names if n.endswith(".jpg")]
        assert len(file_names) == len(set(file_names))


def test_photo_export_folder_name_is_safe(tmp_path) -> None:
    from src.web.export import build_photo_export, export_folder_name

    assert export_folder_name("../../etc") == "etc"
    assert export_folder_name("Patrons Day: 2026") == "Patrons Day_ 2026"
    assert export_folder_name("...") == "ShotSift export"
    originals, rows = _photo_rows(tmp_path)
    job = _job()
    job.name = "../../evil"
    dest = tmp_path / "out.zip"
    build_photo_export(job, rows, originals, dest, min_rating=3)
    with zipfile.ZipFile(dest) as zf:
        assert all(n.startswith("evil/") and ".." not in n for n in zf.namelist())
