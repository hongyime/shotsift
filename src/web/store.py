"""SQLite persistence for jobs (events), scored frames and rating overrides.

One short-lived connection per operation keeps the store safe to use from the
request threads and the background job runner at the same time.
"""
from __future__ import annotations

import json
import sqlite3
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import asdict, dataclass, field, fields
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

STATUSES = ("queued", "processing", "done", "failed")

SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    status TEXT NOT NULL,
    error TEXT,
    upload_count INTEGER NOT NULL DEFAULT 0,
    summary TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS frames (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    job_id TEXT NOT NULL REFERENCES jobs(id) ON DELETE CASCADE,
    original_name TEXT NOT NULL,
    stored_name TEXT NOT NULL,
    burst_id INTEGER NOT NULL DEFAULT -1,
    focus_score REAL NOT NULL DEFAULT 0,
    black_clip REAL NOT NULL DEFAULT 0,
    white_clip REAL NOT NULL DEFAULT 0,
    blink INTEGER NOT NULL DEFAULT 0,
    face_count INTEGER NOT NULL DEFAULT 0,
    keeper_score REAL NOT NULL DEFAULT 0,
    star_rating INTEGER NOT NULL DEFAULT 0,
    is_best INTEGER NOT NULL DEFAULT 0,
    captured_at TEXT,
    has_preview INTEGER NOT NULL DEFAULT 0,
    override_rating INTEGER
);
CREATE INDEX IF NOT EXISTS frames_job ON frames(job_id, burst_id, keeper_score DESC);
"""


def _now() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


@dataclass
class Job:
    id: str
    name: str
    status: str
    created_at: str
    updated_at: str
    upload_count: int = 0
    summary: dict[str, Any] = field(default_factory=dict)
    error: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class FrameRecord:
    original_name: str
    stored_name: str
    burst_id: int = -1
    focus_score: float = 0.0
    black_clip: float = 0.0
    white_clip: float = 0.0
    blink: bool = False
    face_count: int = 0
    keeper_score: float = 0.0
    star_rating: int = 0
    is_best: bool = False
    captured_at: str | None = None
    has_preview: bool = False
    override_rating: int | None = None
    id: int | None = None
    job_id: str | None = None

    @property
    def effective_rating(self) -> int:
        return self.star_rating if self.override_rating is None else self.override_rating

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data.pop("stored_name")
        data["effective_rating"] = self.effective_rating
        return data


_FRAME_COLUMNS = [f.name for f in fields(FrameRecord) if f.name not in ("id", "job_id")]
_BOOL_COLUMNS = {"blink", "is_best", "has_preview"}


def _job(row: sqlite3.Row) -> Job:
    return Job(
        id=row["id"], name=row["name"], status=row["status"], error=row["error"],
        upload_count=row["upload_count"], summary=json.loads(row["summary"] or "{}"),
        created_at=row["created_at"], updated_at=row["updated_at"],
    )


def _frame(row: sqlite3.Row) -> FrameRecord:
    data = {k: row[k] for k in row.keys()}  # noqa: SIM118 - sqlite3.Row is not a Mapping
    for key in _BOOL_COLUMNS:
        data[key] = bool(data[key])
    return FrameRecord(**data)


class Store:
    def __init__(self, db_path: Path) -> None:
        self.db_path = Path(db_path)

    @contextmanager
    def _conn(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.db_path, timeout=30)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        try:
            with conn:
                yield conn
        finally:
            conn.close()

    def init(self) -> None:
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        with self._conn() as conn:
            conn.execute("PRAGMA journal_mode = WAL")
            conn.executescript(SCHEMA)

    def ping(self) -> bool:
        try:
            with self._conn() as conn:
                conn.execute("SELECT 1 FROM jobs LIMIT 1")
            return True
        except sqlite3.Error:
            return False

    # jobs -----------------------------------------------------------------
    def create_job(self, name: str, upload_count: int, job_id: str | None = None) -> Job:
        now = _now()
        job = Job(id=job_id or uuid.uuid4().hex, name=name, status="queued",
                  upload_count=upload_count, created_at=now, updated_at=now)
        with self._conn() as conn:
            conn.execute(
                "INSERT INTO jobs (id, name, status, upload_count, created_at, updated_at)"
                " VALUES (?, ?, ?, ?, ?, ?)",
                (job.id, job.name, job.status, job.upload_count, now, now),
            )
        return job

    def get_job(self, job_id: str) -> Job | None:
        with self._conn() as conn:
            row = conn.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
        return _job(row) if row else None

    def list_jobs(self, limit: int = 100) -> list[Job]:
        with self._conn() as conn:
            rows = conn.execute(
                "SELECT * FROM jobs ORDER BY created_at DESC LIMIT ?", (limit,)).fetchall()
        return [_job(r) for r in rows]

    def set_status(self, job_id: str, status: str, error: str | None = None) -> None:
        if status not in STATUSES:
            raise ValueError(status)
        with self._conn() as conn:
            conn.execute("UPDATE jobs SET status = ?, error = ?, updated_at = ? WHERE id = ?",
                         (status, error, _now(), job_id))

    def save_results(self, job_id: str, frames: list[FrameRecord], summary: dict[str, Any]) -> None:
        placeholders = ", ".join("?" for _ in _FRAME_COLUMNS)
        sql = f"INSERT INTO frames (job_id, {', '.join(_FRAME_COLUMNS)}) VALUES (?, {placeholders})"  # noqa: S608
        with self._conn() as conn:
            conn.execute("DELETE FROM frames WHERE job_id = ?", (job_id,))
            conn.executemany(sql, [
                (job_id, *(getattr(f, c) for c in _FRAME_COLUMNS)) for f in frames
            ])
            conn.execute(
                "UPDATE jobs SET status = 'done', error = NULL, summary = ?, updated_at = ? WHERE id = ?",
                (json.dumps(summary), _now(), job_id),
            )

    def delete_job(self, job_id: str) -> bool:
        with self._conn() as conn:
            cur = conn.execute("DELETE FROM jobs WHERE id = ?", (job_id,))
        return cur.rowcount > 0

    def fail_interrupted(self) -> int:
        with self._conn() as conn:
            cur = conn.execute(
                "UPDATE jobs SET status = 'failed', error = ?, updated_at = ?"
                " WHERE status IN ('queued', 'processing')",
                ("Interrupted by a server restart. Upload the photos again.", _now()),
            )
        return cur.rowcount

    # frames ---------------------------------------------------------------
    def list_frames(self, job_id: str) -> list[FrameRecord]:
        with self._conn() as conn:
            rows = conn.execute(
                "SELECT * FROM frames WHERE job_id = ? ORDER BY burst_id, keeper_score DESC, id",
                (job_id,),
            ).fetchall()
        return [_frame(r) for r in rows]

    def get_frame(self, job_id: str, frame_id: int) -> FrameRecord | None:
        with self._conn() as conn:
            row = conn.execute("SELECT * FROM frames WHERE job_id = ? AND id = ?",
                               (job_id, frame_id)).fetchone()
        return _frame(row) if row else None

    def set_override(self, job_id: str, frame_id: int, rating: int | None) -> FrameRecord | None:
        if rating is not None and not 0 <= rating <= 5:
            raise ValueError("rating must be 0-5 or None")
        with self._conn() as conn:
            conn.execute("UPDATE frames SET override_rating = ? WHERE job_id = ? AND id = ?",
                         (rating, job_id, frame_id))
        return self.get_frame(job_id, frame_id)
