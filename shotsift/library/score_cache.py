"""Persistent per-file score cache (SPEC T25, V15).

Keyed by (absolute path, size, mtime_ns): an unchanged file reuses its prior
score across sessions with no decode/detect; any change to the key forces a
rescore. Stored as JSON in a small SQLite DB in the user data dir.
"""

from __future__ import annotations

import json
import sqlite3
import threading
from pathlib import Path
from typing import Any


def file_key(path: str | Path) -> tuple[str, int, int] | None:
    try:
        st = Path(path).stat()
    except OSError:
        return None
    return (str(Path(path).resolve()), int(st.st_size), int(st.st_mtime_ns))


class ScoreCache:
    def __init__(self, db_path: str | Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        self._conn.execute(
            "CREATE TABLE IF NOT EXISTS scores (path TEXT, size INTEGER, mtime_ns INTEGER,"
            " payload TEXT, PRIMARY KEY (path, size, mtime_ns))"
        )
        self._conn.commit()

    def get(self, source_path: str | Path) -> dict[str, Any] | None:
        key = file_key(source_path)
        if key is None:
            return None
        with self._lock:
            row = self._conn.execute(
                "SELECT payload FROM scores WHERE path=? AND size=? AND mtime_ns=?", key
            ).fetchone()
        return json.loads(row[0]) if row else None

    def put(self, source_path: str | Path, payload: dict[str, Any]) -> None:
        self.put_many([(source_path, payload)])

    def put_many(self, items: list[tuple[str | Path, dict[str, Any]]]) -> None:
        """Batch insert with one commit (V36; the pipeline scores in bulk)."""
        rows = []
        for source_path, payload in items:
            key = file_key(source_path)
            if key is not None:
                rows.append((*key, json.dumps(payload)))
        if not rows:
            return
        with self._lock:
            self._conn.executemany(
                "INSERT OR REPLACE INTO scores (path,size,mtime_ns,payload) VALUES (?,?,?,?)", rows
            )
            self._conn.commit()

    def close(self) -> None:
        with self._lock:
            self._conn.close()
