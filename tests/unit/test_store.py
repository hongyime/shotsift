"""S1.2 / S1.4 / S2.3 / S4.1 — SQLite persistence for jobs, frames and overrides."""
from __future__ import annotations

import re
import time
from pathlib import Path

import pytest

from src.web.store import FrameRecord, Store


@pytest.fixture
def store(tmp_path: Path) -> Store:
    s = Store(tmp_path / "db.sqlite")
    s.init()
    return s


def frames() -> list[FrameRecord]:
    return [
        FrameRecord(original_name="b.jpg", stored_name="0001_b.jpg", burst_id=0, keeper_score=0.4,
                    star_rating=2),
        FrameRecord(original_name="a.jpg", stored_name="0000_a.jpg", burst_id=0, keeper_score=0.8,
                    star_rating=4, is_best=True),
        FrameRecord(original_name="c.jpg", stored_name="0002_c.jpg", burst_id=1, keeper_score=0.7,
                    star_rating=4, is_best=True),
    ]


def test_create_and_get_job(store: Store) -> None:
    job = store.create_job("Gala", upload_count=3)
    assert re.fullmatch(r"[0-9a-f]{32}", job.id)
    assert job.status == "queued"
    fetched = store.get_job(job.id)
    assert fetched is not None
    assert (fetched.name, fetched.upload_count) == ("Gala", 3)
    assert store.get_job("0" * 32) is None


def test_list_jobs_newest_first(store: Store) -> None:
    first = store.create_job("one", 1)
    time.sleep(0.01)
    second = store.create_job("two", 1)
    assert [j.id for j in store.list_jobs()] == [second.id, first.id]


def test_results_round_trip_in_burst_then_score_order(store: Store) -> None:
    job = store.create_job("Gala", 3)
    store.save_results(job.id, frames(), {"burst_count": 2})
    rows = store.list_frames(job.id)
    assert [r.original_name for r in rows] == ["a.jpg", "b.jpg", "c.jpg"]
    assert all(r.id is not None and r.job_id == job.id for r in rows)
    reloaded = store.get_job(job.id)
    assert reloaded is not None
    assert reloaded.status == "done"
    assert reloaded.summary == {"burst_count": 2}


def test_override_sets_and_clears(store: Store) -> None:
    job = store.create_job("Gala", 3)
    store.save_results(job.id, frames(), {})
    frame = store.list_frames(job.id)[1]
    assert frame.effective_rating == 2
    updated = store.set_override(job.id, frame.id, 5)
    assert updated is not None and updated.effective_rating == 5
    assert store.get_frame(job.id, frame.id).override_rating == 5
    cleared = store.set_override(job.id, frame.id, None)
    assert cleared is not None and cleared.effective_rating == 2
    assert store.set_override(job.id, 99999, 3) is None
    with pytest.raises(ValueError):
        store.set_override(job.id, frame.id, 9)


def test_frame_lookup_is_scoped_to_job(store: Store) -> None:
    a = store.create_job("a", 3)
    b = store.create_job("b", 0)
    store.save_results(a.id, frames(), {})
    frame_id = store.list_frames(a.id)[0].id
    assert store.get_frame(b.id, frame_id) is None


def test_delete_job_removes_frames(store: Store) -> None:
    job = store.create_job("Gala", 3)
    store.save_results(job.id, frames(), {})
    assert store.delete_job(job.id) is True
    assert store.get_job(job.id) is None
    assert store.list_frames(job.id) == []
    assert store.delete_job(job.id) is False


def test_fail_interrupted_only_touches_unfinished_jobs(store: Store) -> None:
    queued = store.create_job("q", 1)
    running = store.create_job("r", 1)
    store.set_status(running.id, "processing")
    done = store.create_job("d", 0)
    store.save_results(done.id, [], {})
    assert store.fail_interrupted() == 2
    assert store.get_job(queued.id).status == "failed"
    assert "restart" in (store.get_job(running.id).error or "")
    assert store.get_job(done.id).status == "done"


def test_ping(store: Store) -> None:
    assert store.ping() is True
