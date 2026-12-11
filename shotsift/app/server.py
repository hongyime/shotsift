"""Local FastAPI server (SPEC T9): 127.0.0.1 only, per-launch token, Host check (V4)."""

from __future__ import annotations

import secrets
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from ..core.discover import discover
from ..core.pipeline import score_photos
from ..library.cache import DerivativeCache
from ..library.paths import cache_dir as default_cache_dir
from ..library.paths import data_dir as default_data_dir
from ..library.score_cache import ScoreCache
from ..library.session import SessionStore

_STATIC = Path(__file__).parent / "static"
_LOCAL_HOSTS = {"127.0.0.1", "localhost", "::1"}


@dataclass
class Settings:
    token: str = field(default_factory=lambda: secrets.token_urlsafe(24))
    data_dir: Path = field(default_factory=default_data_dir)
    cache_dir: Path = field(default_factory=default_cache_dir)
    workers: int | None = None


class _ProgressWriter:
    """Throttled set_progress sink (V36): at most one DB commit per interval."""

    def __init__(self, store: SessionStore, session_id: int, interval: float = 0.25) -> None:
        self._store = store
        self._session_id = session_id
        self._interval = interval
        self._last = -interval
        self._clock = time.monotonic

    def __call__(self, phase: str, done: int, total: int) -> None:
        now = self._clock()
        if now - self._last >= self._interval:
            self._last = now
            self._store.set_progress(self._session_id, "scoring", phase, done, total)


def _run_scan(app: FastAPI, session_id: int, folder: str) -> None:
    store: SessionStore = app.state.store
    settings: Settings = app.state.settings
    try:
        store.set_progress(session_id, "scanning", "discovering", 0, 0)
        photos = discover(folder)
        store.set_progress(session_id, "scoring", "scoring", 0, len(photos))

        progress = _ProgressWriter(store, session_id)

        result = score_photos(
            photos,
            workers=settings.workers,
            progress=progress,
            score_cache=getattr(app.state, "score_cache", None),
        )
        store.upsert_scored(session_id, result.scored)
        store.prune_missing(session_id, {p.pid for p in photos})
        store.set_progress(session_id, "done", "done", len(photos), len(photos))
    except Exception as exc:  # noqa: BLE001 - surfaced via session status
        store.set_progress(session_id, "error", "error", 0, 0, error=str(exc))
    finally:
        app.state.scan_threads.pop(session_id, None)


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings()
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    settings.cache_dir.mkdir(parents=True, exist_ok=True)
    app = FastAPI(title="ShotSift", docs_url=None, redoc_url=None, openapi_url=None)
    app.state.settings = settings
    app.state.store = SessionStore(settings.data_dir / "shotsift.db")
    app.state.cache = DerivativeCache(settings.cache_dir)
    app.state.score_cache = ScoreCache(settings.data_dir / "scores.db")
    app.state.exports: dict[int, dict[str, Any]] = {}
    app.state.exports_lock = threading.Lock()
    app.state.next_export_id = 1
    app.state.export_locks: dict[str, threading.Lock] = {}  # per-destination job locks (V30)
    app.state.finish_lock = threading.Lock()
    # Background scan threads tracked so tests/shutdown can join them.
    app.state.scan_threads: dict[int, threading.Thread] = {}

    @app.middleware("http")
    async def guard(request: Request, call_next):
        host = (request.headers.get("host") or "").split(":")[0].strip().lower()
        if request.url.path.startswith("/api/") and host not in _LOCAL_HOSTS:
            return JSONResponse({"error": "Host header rejected"}, status_code=403)
        if request.url.path.startswith("/api/"):
            def ok(value: str) -> bool:
                return bool(value) and secrets.compare_digest(value, settings.token)

            query_ok = request.method == "GET" and ok(request.query_params.get("t") or "")
            authed = (
                ok(request.headers.get("x-shotsift-token") or "")
                or ok(request.cookies.get("shotsift_token") or "")
                or query_ok
            )
            if not authed:
                return JSONResponse({"error": "missing or invalid token"}, status_code=401)
        response = await call_next(request)
        if request.method == "GET":
            boot = request.query_params.get("t") or ""
            have = request.cookies.get("shotsift_token") or ""
            if (
                boot
                and secrets.compare_digest(boot, settings.token)
                and not secrets.compare_digest(have, settings.token)
            ):
                response.set_cookie(
                    "shotsift_token", settings.token, httponly=True, samesite="strict", path="/"
                )
        return response

    @app.get("/")
    def index() -> FileResponse:
        return FileResponse(_STATIC / "index.html")

    app.mount("/static", StaticFiles(directory=_STATIC), name="static")

    from .routes import actions, browse, cache, exports, finish, sessions

    for module in (browse, sessions, actions, finish, exports, cache):
        app.include_router(module.router)
    return app


def start_scan(app: FastAPI, session_id: int, folder: str) -> None:
    thread = threading.Thread(target=_run_scan, args=(app, session_id, folder), daemon=True)
    app.state.scan_threads[session_id] = thread
    thread.start()
