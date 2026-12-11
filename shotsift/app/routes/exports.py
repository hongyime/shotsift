"""Exports API (SPEC C2/T18-T20): background export job + single-source docs (V9)."""

from __future__ import annotations

import threading
from pathlib import Path

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from ...export.copy import estimate_export, run_export
from ...export.docs import EXPORT_DOCS_BLOCK, export_docs_text
from ...library.filenames import safe_filename

router = APIRouter()


class ExportBody(BaseModel):
    session_id: int | None = None
    dest: str
    event_name: str = "event"
    min_rating: int = 3
    kinds: str = "both"
    resolve_mode: str = "auto"
    xmp: bool = False


def _acquire_export_lock(request: Request, body: ExportBody) -> threading.Lock | None:
    """One running export per destination/event (V30); None means busy (409)."""
    app = request.app
    key = str(Path(body.dest).resolve() / (safe_filename(body.event_name) or "event"))
    with app.state.exports_lock:
        lock = app.state.export_locks.setdefault(key, threading.Lock())
    return lock if lock.acquire(blocking=False) else None


def _start(request: Request, session_id: int, body: ExportBody, lock: threading.Lock) -> dict:
    app = request.app
    store = app.state.store
    photos = store.all_photos(session_id)
    with app.state.exports_lock:
        export_id = app.state.next_export_id
        app.state.next_export_id += 1
        app.state.exports[export_id] = {
            "id": export_id,
            "session_id": session_id,
            "status": "running",
            "done": 0,
            "total": 0,
            "current": "",
            "result": None,
            "error": "",
        }

    def progress(done: int, total: int, current: str) -> None:
        with app.state.exports_lock:
            job = app.state.exports[export_id]
            job.update(done=done, total=total, current=current)

    def run() -> None:
        try:
            result = run_export(
                photos,
                body.dest,
                body.event_name,
                min_rating=body.min_rating,
                kinds=body.kinds,
                resolve_mode=body.resolve_mode,
                xmp=body.xmp,
                progress=progress,
            )
            with app.state.exports_lock:
                app.state.exports[export_id].update(status="done", result=result)
        except Exception as exc:  # noqa: BLE001 - surfaced in job state
            with app.state.exports_lock:
                app.state.exports[export_id].update(status="error", error=str(exc))
        finally:
            lock.release()

    threading.Thread(target=run, daemon=True).start()
    return app.state.exports[export_id]


@router.post("/api/exports")
def create_export(request: Request, body: ExportBody):
    if body.session_id is None:
        return JSONResponse({"error": "session_id is required"}, status_code=400)
    if request.app.state.store.get_session(body.session_id) is None:
        return JSONResponse({"error": "session not found"}, status_code=404)
    if not body.dest:
        return JSONResponse({"error": "dest is required"}, status_code=400)
    lock = _acquire_export_lock(request, body)
    if lock is None:
        return JSONResponse({"error": "an export to this destination is already running"}, status_code=409)
    return _start(request, body.session_id, body, lock)


@router.post("/api/sessions/{session_id}/exports")
def create_session_export(request: Request, session_id: int, body: ExportBody):
    if request.app.state.store.get_session(session_id) is None:
        return JSONResponse({"error": "session not found"}, status_code=404)
    lock = _acquire_export_lock(request, body)
    if lock is None:
        return JSONResponse({"error": "an export to this destination is already running"}, status_code=409)
    return _start(request, session_id, body, lock)


@router.get("/api/exports/{export_id}")
def get_export(request: Request, export_id: int):
    with request.app.state.exports_lock:
        job = request.app.state.exports.get(export_id)
    if job is None:
        return JSONResponse({"error": "export not found"}, status_code=404)
    return job


@router.get("/api/export-estimate")
def export_estimate(
    request: Request, session_id: int, min_rating: int = 3, kinds: str = "both", resolve_mode: str = "auto"
):
    store = request.app.state.store
    if store.get_session(session_id) is None:
        return JSONResponse({"error": "session not found"}, status_code=404)
    try:
        return estimate_export(store.all_photos(session_id), min_rating, kinds, resolve_mode)
    except ValueError as exc:
        return JSONResponse({"error": str(exc)}, status_code=400)


@router.get("/api/export-docs")
def export_docs(request: Request, kind: str = "both"):
    return {"kind": kind, "text": export_docs_text(kind), "block": EXPORT_DOCS_BLOCK}
