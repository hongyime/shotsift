"""SQLite session store (SPEC C3/T8): sessions, photos, actions (undo), moves."""

from __future__ import annotations

import sqlite3
import threading
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

_SORTS = {
    "capture": "pid ASC",
    "keeper_asc": "keeper_score ASC, pid ASC",
    "keeper_desc": "keeper_score DESC, pid ASC",
}

SCHEMA = """
CREATE TABLE IF NOT EXISTS sessions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    folder TEXT NOT NULL UNIQUE,
    status TEXT NOT NULL DEFAULT 'new',
    phase TEXT NOT NULL DEFAULT '',
    done INTEGER NOT NULL DEFAULT 0,
    total INTEGER NOT NULL DEFAULT 0,
    error TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS photos (
    session_id INTEGER NOT NULL,
    pid TEXT NOT NULL,
    folder TEXT NOT NULL,
    name TEXT NOT NULL,
    kind TEXT NOT NULL,
    raw_path TEXT, jpeg_path TEXT, other_path TEXT,
    captured_at TEXT, subsec REAL NOT NULL DEFAULT 0,
    make TEXT NOT NULL DEFAULT '', model TEXT NOT NULL DEFAULT '',
    width INTEGER NOT NULL DEFAULT 0, height INTEGER NOT NULL DEFAULT 0,
    orientation INTEGER NOT NULL DEFAULT 1, sequence INTEGER, meta_source TEXT NOT NULL DEFAULT '',
    focus_score REAL NOT NULL DEFAULT 0, black_clip REAL NOT NULL DEFAULT 0,
    white_clip REAL NOT NULL DEFAULT 0, blink INTEGER NOT NULL DEFAULT 0,
    keeper_score REAL NOT NULL DEFAULT 0, burst_id INTEGER NOT NULL DEFAULT -1,
    burst_size INTEGER NOT NULL DEFAULT 1, ai_hint TEXT NOT NULL DEFAULT '',
    ai_best INTEGER NOT NULL DEFAULT 0, suggested_stars INTEGER NOT NULL DEFAULT 0,
    dhash TEXT NOT NULL DEFAULT '0x0', preview_ok INTEGER NOT NULL DEFAULT 0,
    rating INTEGER, rejected INTEGER NOT NULL DEFAULT 0, moved INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (session_id, pid)
);
CREATE TABLE IF NOT EXISTS actions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id INTEGER NOT NULL, batch INTEGER NOT NULL, pid TEXT NOT NULL,
    action TEXT NOT NULL, value INTEGER,
    prev_rating INTEGER, prev_rejected INTEGER NOT NULL DEFAULT 0,
    undone INTEGER NOT NULL DEFAULT 0, created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS moves (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id INTEGER NOT NULL, pid TEXT NOT NULL, kind TEXT NOT NULL,
    from_path TEXT NOT NULL, to_path TEXT NOT NULL, restored INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);
"""


def _now() -> str:
    return datetime.now(UTC).isoformat()


class SessionStore:
    def __init__(self, db_path: str | Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()  # RLock: apply_action re-enters via get_photo
        self._conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.executescript(SCHEMA)
        cols = {r[1] for r in self._conn.execute("PRAGMA table_info(sessions)").fetchall()}
        for col, decl in (
            ("current_pid", "TEXT NOT NULL DEFAULT ''"),
            ("view", "TEXT NOT NULL DEFAULT 'grid'"),
            ("selected_pids", "TEXT NOT NULL DEFAULT '[]'"),
            ("sort_mode", "TEXT NOT NULL DEFAULT 'capture'"),
        ):
            if col not in cols:
                self._conn.execute(f"ALTER TABLE sessions ADD COLUMN {col} {decl}")  # noqa: S608 - constants
        self._conn.commit()

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    # -- sessions ---------------------------------------------------------
    def create_session(self, folder: str) -> int:
        """Get-or-create by folder: reopening the same folder resumes the cull (V7)."""
        folder = str(Path(folder).resolve())
        with self._lock:
            row = self._conn.execute("SELECT id FROM sessions WHERE folder=?", (folder,)).fetchone()
            if row:
                return int(row["id"])
            now = _now()
            cur = self._conn.execute(
                "INSERT INTO sessions (folder, status, created_at, updated_at) VALUES (?,?,?,?)",
                (folder, "new", now, now),
            )
            self._conn.commit()
            return int(cur.lastrowid)

    def get_session(self, session_id: int) -> dict[str, Any] | None:
        with self._lock:
            row = self._conn.execute("SELECT * FROM sessions WHERE id=?", (session_id,)).fetchone()
        if row is None:
            return None
        out = dict(row)
        raw = out.get("selected_pids")
        if isinstance(raw, str):
            try:
                import json as _json

                out["selected_pids"] = _json.loads(raw)
            except ValueError:
                out["selected_pids"] = []
        return out

    def set_state(
        self,
        session_id: int,
        current_pid: str,
        view: str,
        selected_pids: list[str],
        sort_mode: str = "capture",
    ) -> dict[str, Any] | None:
        import json as _json

        with self._lock:
            self._conn.execute(
                "UPDATE sessions SET current_pid=?, view=?, selected_pids=?, sort_mode=?,"
                " updated_at=? WHERE id=?",
                (current_pid, view, _json.dumps(list(selected_pids)), sort_mode, _now(), session_id),
            )
            self._conn.commit()
        return self.get_session(session_id)

    def list_sessions(self) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute("SELECT * FROM sessions ORDER BY updated_at DESC, id DESC").fetchall()
        out = []
        for r in rows:
            d = dict(r)
            d["photo_count"] = self.count_photos(d["id"])
            out.append(d)
        return out

    def set_progress(
        self, session_id: int, status: str, phase: str, done: int, total: int, error: str = ""
    ) -> None:
        with self._lock:
            self._conn.execute(
                "UPDATE sessions SET status=?, phase=?, done=?, total=?, error=?, updated_at=? WHERE id=?",
                (status, phase, done, total, error, _now(), session_id),
            )
            self._conn.commit()

    # -- photos -----------------------------------------------------------
    def upsert_scored(self, session_id: int, scored: Any) -> None:
        """Insert/update scored photos, preserving user rating/rejected/moved (V7)."""
        with self._lock:
            for s in scored:
                p = s.photo
                m = s.meta
                self._conn.execute(
                    """INSERT INTO photos (session_id,pid,folder,name,kind,raw_path,jpeg_path,other_path,
                        captured_at,subsec,make,model,width,height,orientation,sequence,meta_source,
                        focus_score,black_clip,white_clip,blink,keeper_score,burst_id,burst_size,
                        ai_hint,ai_best,suggested_stars,dhash,preview_ok)
                       VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                       ON CONFLICT(session_id,pid) DO UPDATE SET
                        folder=excluded.folder,name=excluded.name,kind=excluded.kind,
                        raw_path=excluded.raw_path,jpeg_path=excluded.jpeg_path,other_path=excluded.other_path,
                        captured_at=excluded.captured_at,subsec=excluded.subsec,make=excluded.make,
                        model=excluded.model,width=excluded.width,height=excluded.height,
                        orientation=excluded.orientation,sequence=excluded.sequence,meta_source=excluded.meta_source,
                        focus_score=excluded.focus_score,black_clip=excluded.black_clip,white_clip=excluded.white_clip,
                        blink=excluded.blink,keeper_score=excluded.keeper_score,burst_id=excluded.burst_id,
                        burst_size=excluded.burst_size,ai_hint=excluded.ai_hint,ai_best=excluded.ai_best,
                        suggested_stars=excluded.suggested_stars,dhash=excluded.dhash,preview_ok=excluded.preview_ok""",
                    (
                        session_id,
                        p.pid,
                        p.folder,
                        p.name,
                        p.kind,
                        p.raw_path,
                        p.jpeg_path,
                        p.other_path,
                        m.captured_at.isoformat() if m.captured_at else None,
                        m.subsec,
                        m.make,
                        m.model,
                        m.width,
                        m.height,
                        m.orientation,
                        m.sequence,
                        m.source,
                        float(s.focus_score),
                        float(s.black_clip),
                        float(s.white_clip),
                        int(s.blink),
                        float(s.keeper_score),
                        int(s.burst_id),
                        int(s.burst_size),
                        s.ai_hint,
                        int(s.ai_best),
                        int(s.suggested_stars),
                        f"0x{int(s.dhash):016x}",
                        int(s.preview_ok),
                    ),
                )
            self._conn.execute("UPDATE sessions SET updated_at=? WHERE id=?", (_now(), session_id))
            self._conn.commit()

    def count_photos(self, session_id: int) -> int:
        with self._lock:
            return int(
                self._conn.execute(
                    "SELECT COUNT(*) c FROM photos WHERE session_id=?", (session_id,)
                ).fetchone()["c"]
            )

    def page_photos(
        self,
        session_id: int,
        offset: int = 0,
        limit: int = 100,
        hint: str | None = None,
        min_rating: int | None = None,
        sort: str = "capture",
    ) -> tuple[list[dict[str, Any]], int]:
        where = "session_id=?"
        params: list[Any] = [session_id]
        if hint:
            where += " AND ai_hint=?"
            params.append(hint)
        if min_rating is not None:
            where += " AND rating>=?"
            params.append(min_rating)
        with self._lock:
            total = int(
                # where contains only constant fragments; all values are bound params.
                self._conn.execute(
                    f"SELECT COUNT(*) c FROM photos WHERE {where}",  # noqa: S608
                    params,
                ).fetchone()["c"]
            )
            order = _SORTS.get(sort, _SORTS["capture"])
            rows = self._conn.execute(
                f"SELECT * FROM photos WHERE {where} ORDER BY {order} LIMIT ? OFFSET ?",  # noqa: S608
                (*params, limit, offset),
            ).fetchall()
        return [self._photo_dict(r) for r in rows], total

    def all_photos(self, session_id: int) -> list[dict[str, Any]]:
        photos, _ = self.page_photos(session_id, 0, 1 << 30)
        return photos

    def prune_missing(self, session_id: int, keep_pids: set[str]) -> int:
        """Delete photos (and their actions/moves/state refs) not in `keep_pids` (V28)."""
        import json as _json

        with self._lock:
            rows = self._conn.execute(
                "SELECT pid FROM photos WHERE session_id=?", (session_id,)
            ).fetchall()
            gone = [r["pid"] for r in rows if r["pid"] not in keep_pids]
            if not gone:
                return 0
            for pid in gone:
                self._conn.execute(
                    "DELETE FROM photos WHERE session_id=? AND pid=?", (session_id, pid)
                )
                self._conn.execute(
                    "DELETE FROM actions WHERE session_id=? AND pid=?", (session_id, pid)
                )
                self._conn.execute(
                    "DELETE FROM moves WHERE session_id=? AND pid=?", (session_id, pid)
                )
            sess = self._conn.execute(
                "SELECT current_pid, selected_pids FROM sessions WHERE id=?", (session_id,)
            ).fetchone()
            if sess is not None:
                try:
                    selected = [p for p in _json.loads(sess["selected_pids"] or "[]") if p in keep_pids]
                except ValueError:
                    selected = []
                current = sess["current_pid"] if sess["current_pid"] in keep_pids else ""
                self._conn.execute(
                    "UPDATE sessions SET current_pid=?, selected_pids=?, updated_at=? WHERE id=?",
                    (current, _json.dumps(selected), _now(), session_id),
                )
            self._conn.commit()
            return len(gone)

    def get_photo(self, session_id: int, pid: str) -> dict[str, Any] | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM photos WHERE session_id=? AND pid=?", (session_id, pid)
            ).fetchone()
        return self._photo_dict(row) if row else None

    @staticmethod
    def _photo_dict(row: sqlite3.Row) -> dict[str, Any]:
        d = dict(row)
        for k in ("blink", "ai_best", "preview_ok", "rejected", "moved"):
            d[k] = bool(d[k])
        if isinstance(d.get("dhash"), str):
            d["dhash"] = int(d["dhash"], 16)
        d["primary_path"] = d.get("raw_path") or d.get("jpeg_path") or d.get("other_path") or ""
        d["paths"] = [p for p in (d.get("raw_path"), d.get("jpeg_path"), d.get("other_path")) if p]
        return d

    # -- actions (V6: only these set rating) ------------------------------
    def _next_batch(self, session_id: int) -> int:
        row = self._conn.execute(
            "SELECT COALESCE(MAX(batch),0)+1 b FROM actions WHERE session_id=?", (session_id,)
        ).fetchone()
        return int(row["b"])

    def _record_action(
        self,
        session_id: int,
        batch: int,
        pid: str,
        action: str,
        value: int | None,
        prev_rating: int | None,
        prev_rejected: int,
        new_rating: int | None,
        new_rejected: int | None,
    ) -> dict[str, Any] | None:
        """One undo-log row + photo update inside the caller's batch lock/commit (T53 merge)."""
        self._conn.execute(
            "INSERT INTO actions (session_id,batch,pid,action,value,"
            "prev_rating,prev_rejected,created_at)"
            " VALUES (?,?,?,?,?,?,?,?)",
            (session_id, batch, pid, action, value, prev_rating, prev_rejected, _now()),
        )
        if new_rejected is None:
            self._conn.execute(
                "UPDATE photos SET rating=? WHERE session_id=? AND pid=?",
                (new_rating, session_id, pid),
            )
        else:
            self._conn.execute(
                "UPDATE photos SET rating=?, rejected=? WHERE session_id=? AND pid=?",
                (new_rating, new_rejected, session_id, pid),
            )
        return self.get_photo(session_id, pid)

    def apply_action(
        self, session_id: int, pids: list[str], action: str, value: int | None = None
    ) -> list[dict[str, Any]]:
        if action not in ("rate", "reject", "clear"):
            raise ValueError(f"unknown action {action!r}")
        if action == "rate" and (value is None or not (1 <= int(value) <= 5)):
            raise ValueError("rate requires value 1-5")  # V26: validate before any write/delete
        rate_value = int(value) if action == "rate" else None
        pids = list(dict.fromkeys(pids))
        out: list[dict[str, Any]] = []
        with self._lock:
            try:
                self._conn.execute("DELETE FROM actions WHERE session_id=? AND undone=1", (session_id,))
                batch = self._next_batch(session_id)
                for pid in pids:
                    row = self._conn.execute(
                        "SELECT rating, rejected FROM photos WHERE session_id=? AND pid=?",
                        (session_id, pid),
                    ).fetchone()
                    if row is None:
                        continue
                    prev_rating, prev_rejected = row["rating"], int(row["rejected"])
                    if action == "rate":
                        assert rate_value is not None
                        new_rating, new_rejected = rate_value, 0
                    elif action == "reject":
                        new_rating, new_rejected = prev_rating, 1
                    else:  # clear
                        new_rating, new_rejected = None, 0
                    photo = self._record_action(
                        session_id,
                        batch,
                        pid,
                        action,
                        value,
                        prev_rating,
                        prev_rejected,
                        new_rating,
                        new_rejected,
                    )
                    if photo:
                        out.append(photo)
                self._conn.execute("UPDATE sessions SET updated_at=? WHERE id=?", (_now(), session_id))
                self._conn.commit()
            except Exception:
                self._conn.rollback()
                raise
        return out

    def undo(self, session_id: int) -> list[dict[str, Any]]:
        with self._lock:
            row = self._conn.execute(
                "SELECT MAX(batch) b FROM actions WHERE session_id=? AND undone=0", (session_id,)
            ).fetchone()
            if row is None or row["b"] is None:
                return []
            batch = int(row["b"])
            rows = self._conn.execute(
                "SELECT * FROM actions WHERE session_id=? AND batch=? AND undone=0 ORDER BY id DESC",
                (session_id, batch),
            ).fetchall()  # V26: newest prev-state first, so a photo ends at its pre-batch state
            out = []
            for r in rows:
                self._conn.execute(
                    "UPDATE photos SET rating=?, rejected=? WHERE session_id=? AND pid=?",
                    (r["prev_rating"], int(r["prev_rejected"]), session_id, r["pid"]),
                )
                self._conn.execute("UPDATE actions SET undone=1 WHERE id=?", (r["id"],))
                photo = self.get_photo(session_id, r["pid"])
                if photo:
                    out.append(photo)
            self._conn.commit()
            return out

    def accept_ai(self, session_id: int) -> list[dict[str, Any]]:
        """Bulk-apply AI picks (ai_best -> suggested stars). The only bulk rating path (V6)."""
        with self._lock:
            pids = [
                r["pid"]
                for r in self._conn.execute(
                    "SELECT pid FROM photos WHERE session_id=? AND ai_best=1 AND rejected=0", (session_id,)
                ).fetchall()
            ]
            suggested = {
                r["pid"]: r["suggested_stars"]
                for r in self._conn.execute(
                    "SELECT pid, suggested_stars FROM photos WHERE session_id=? AND ai_best=1", (session_id,)
                ).fetchall()
            }
        out: list[dict[str, Any]] = []
        # One undo batch: emulate via direct updates + action rows.
        with self._lock:
            try:
                self._conn.execute("DELETE FROM actions WHERE session_id=? AND undone=1", (session_id,))
                batch = self._next_batch(session_id)
                for pid in pids:
                    row = self._conn.execute(
                        "SELECT rating, rejected FROM photos WHERE session_id=? AND pid=?",
                        (session_id, pid),
                    ).fetchone()
                    if row is None:
                        continue
                    stars = max(1, min(5, int(suggested.get(pid, 3) or 3)))
                    photo = self._record_action(
                        session_id,
                        batch,
                        pid,
                        "accept-ai",
                        stars,
                        row["rating"],
                        int(row["rejected"]),
                        stars,
                        None,
                    )
                    if photo:
                        out.append(photo)
                self._conn.commit()
            except Exception:
                self._conn.rollback()
                raise
        return out

    def history(self, session_id: int) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT batch, MIN(action) AS action, COUNT(*) AS n, MIN(created_at) AS created_at,"
                " MIN(undone) AS undone FROM actions WHERE session_id=? GROUP BY batch ORDER BY batch DESC",
                (session_id,),
            ).fetchall()
        return [
            {
                "batch": int(r["batch"]),
                "action": r["action"],
                "count": int(r["n"]),
                "created_at": r["created_at"],
                "undone": bool(r["undone"]),
            }
            for r in rows
        ]

    def redo(self, session_id: int) -> list[dict[str, Any]]:
        with self._lock:
            row = self._conn.execute(
                "SELECT MIN(batch) b FROM actions WHERE session_id=? AND undone=1"
                " AND batch > COALESCE((SELECT MAX(batch) FROM actions WHERE session_id=? AND undone=0), 0)",
                (session_id, session_id),
            ).fetchone()
            if row is None or row["b"] is None:
                return []
            batch = int(row["b"])
            rows = self._conn.execute(
                "SELECT * FROM actions WHERE session_id=? AND batch=? AND undone=1 ORDER BY id",
                (session_id, batch),
            ).fetchall()
            out = []
            for r in rows:
                if r["action"] == "rate":
                    self._conn.execute(
                        "UPDATE photos SET rating=?, rejected=0 WHERE session_id=? AND pid=?",
                        (r["value"], session_id, r["pid"]),
                    )
                elif r["action"] == "reject":
                    self._conn.execute(
                        "UPDATE photos SET rejected=1 WHERE session_id=? AND pid=?", (session_id, r["pid"])
                    )
                elif r["action"] == "accept-ai":
                    self._conn.execute(
                        "UPDATE photos SET rating=? WHERE session_id=? AND pid=?",
                        (r["value"], session_id, r["pid"]),
                    )
                else:  # clear
                    self._conn.execute(
                        "UPDATE photos SET rating=NULL, rejected=0 WHERE session_id=? AND pid=?",
                        (session_id, r["pid"]),
                    )
                self._conn.execute("UPDATE actions SET undone=0 WHERE id=?", (r["id"],))
                photo = self.get_photo(session_id, r["pid"])
                if photo:
                    out.append(photo)
            self._conn.commit()
            return out

    # -- moves ------------------------------------------------------------
    def set_moved(self, session_id: int, pid: str, moved: bool) -> None:
        with self._lock:
            self._conn.execute(
                "UPDATE photos SET moved=? WHERE session_id=? AND pid=?", (int(moved), session_id, pid)
            )
            self._conn.commit()

    def record_move(self, session_id: int, pid: str, kind: str, from_path: str, to_path: str) -> int:
        with self._lock:
            cur = self._conn.execute(
                "INSERT INTO moves (session_id,pid,kind,from_path,to_path,created_at) VALUES (?,?,?,?,?,?)",
                (session_id, pid, kind, from_path, to_path, _now()),
            )
            self._conn.commit()
            return int(cur.lastrowid)

    def pending_finish_moves(self, session_id: int) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM moves WHERE session_id=? AND kind='finish' AND restored=0 ORDER BY id",
                (session_id,),
            ).fetchall()
        return [dict(r) for r in rows]

    def mark_restored(self, move_id: int) -> None:
        with self._lock:
            self._conn.execute("UPDATE moves SET restored=1 WHERE id=?", (move_id,))
            self._conn.commit()
