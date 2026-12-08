"""S0.2 — the culling pipeline is a library shared by the CLI and the web app."""
from __future__ import annotations

from pathlib import Path

from src.ingest import read_frame
from src.pipeline import PipelineResult, score_paths
from tests.helpers import BURST_START, write_burst, write_photo


def test_exif_capture_time_and_serial_are_read(tmp_path: Path) -> None:
    path = write_photo(tmp_path / "a.jpg", taken_at=BURST_START, serial="CAM-7")
    frame = read_frame(str(path))
    assert frame.captured_at == BURST_START
    assert frame.camera_serial == "CAM-7"
    assert (frame.width, frame.height) == (320, 240)


def test_score_paths_groups_bursts_and_picks_the_sharp_frame(tmp_path: Path) -> None:
    photos = write_burst(tmp_path)
    result = score_paths([str(p) for p in photos.values()])

    assert isinstance(result, PipelineResult)
    assert len(result.scored) == 4
    assert len(result.bursts) == 2
    by_name = {Path(s.frame.path).name: s for s in result.scored}
    assert by_name["burst_sharp.jpg"].is_burst_best
    assert not by_name["burst_soft.jpg"].is_burst_best
    assert not by_name["burst_dark.jpg"].is_burst_best
    assert by_name["burst_sharp.jpg"].burst_id == by_name["burst_soft.jpg"].burst_id
    assert by_name["burst_sharp.jpg"].star_rating > by_name["burst_soft.jpg"].star_rating


def test_score_paths_reports_unreadable_files(tmp_path: Path) -> None:
    good = write_photo(tmp_path / "good.jpg", taken_at=BURST_START)
    bad = tmp_path / "bad.jpg"
    bad.write_bytes(b"not an image")
    result = score_paths([str(good), str(bad)])
    assert [Path(p).name for p in result.unreadable] == ["bad.jpg"]
    summary = result.summary()
    assert summary["discovered_frame_count"] == 2
    assert summary["scored_frame_count"] == 1
    assert summary["unreadable_frame_count"] == 1
    assert summary["burst_count"] == 1
    assert sum(summary["star_rating_counts"].values()) == 1


def test_score_paths_empty_input() -> None:
    result = score_paths([])
    assert result.scored == []
    assert result.summary()["burst_count"] == 0
