"""Sessions API (SPEC C2/T10): create (background scan), status, paged photos, derivatives."""

from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, Request
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel

from ...library.cache import PREVIEW_PX, THUMB_PX
from ..server import start_scan

router = APIRouter()


class CreateSession(BaseModel):
    folder: str


def _session_payload(request: Request, session_id: int) -> dict | None:
    store = request.app.state.store
    session = store.get_session(session_id)
    if session is None:
        return None
    session["photo_count"] = store.count_photos(session_id)
    return session


@router.post("/api/sessions")
def create_session(request: Request, body: CreateSession):
    folder = Path(body.folder).expanduser()
    if not folder.is_dir():
        return JSONResponse({"error": f"folder does not exist: {folder}"}, status_code=400)
    store = request.app.state.store
    session_id = store.create_session(str(folder.resolve()))
    # Always (re)discover so new/removed files show up (V28); never run two scans at once.
    thread = request.app.state.scan_threads.get(session_id)
    if not (thread and thread.is_alive()):
        start_scan(request.app, session_id, str(folder.resolve()))
    return _session_payload(request, session_id)


@router.get("/api/sessions")
def list_sessions(request: Request):
    return {"sessions": request.app.state.store.list_sessions()}


@router.get("/api/sessions/{session_id}")
def get_session(request: Request, session_id: int):
    payload = _session_payload(request, session_id)
    if payload is None:
        return JSONResponse({"error": "session not found"}, status_code=404)
    return payload


@router.get("/api/sessions/{session_id}/photos")
def page_photos(
    request: Request,
    session_id: int,
    offset: int = 0,
    limit: int = 100,
    hint: str | None = None,
    min_rating: int | None = None,
    sort: str = "capture",
):
    store = request.app.state.store
    if store.get_session(session_id) is None:
        return JSONResponse({"error": "session not found"}, status_code=404)
    photos, total = store.page_photos(
        session_id, max(0, offset), max(1, min(limit, 1000)), hint, min_rating, sort
    )
    return {"photos": photos, "total": total, "offset": offset, "limit": limit}


def _derivative(request: Request, session_id: int, pid: str, max_px: int):
    store = request.app.state.store
    photo = store.get_photo(session_id, pid)
    if photo is None:
        return JSONResponse({"error": "photo not found"}, status_code=404)
    source = photo.get("jpeg_path") or photo.get("primary_path") or ""
    cache = request.app.state.cache
    orientation = photo.get("orientation")
    derived = cache.get(source, max_px, orientation=orientation) if source else None
    if derived is None and photo.get("raw_path"):
        derived = cache.get(photo["raw_path"], max_px, orientation=orientation)
    if derived is None:
        return JSONResponse({"error": "no preview"}, status_code=404)
    return FileResponse(str(derived), media_type="image/jpeg")


@router.get("/api/sessions/{session_id}/photos/{pid:path}/thumb")
def thumb(request: Request, session_id: int, pid: str):
    return _derivative(request, session_id, pid, THUMB_PX)


@router.get("/api/sessions/{session_id}/photos/{pid:path}/preview")
def preview(request: Request, session_id: int, pid: str):
    return _derivative(request, session_id, pid, PREVIEW_PX)


class StateBody(BaseModel):
    current_pid: str = ""
    view: str = "grid"
    selected_pids: list[str] = []
    sort_mode: str = "capture"


@router.post("/api/sessions/{session_id}/state")
def set_state(request: Request, session_id: int, body: StateBody):
    store = request.app.state.store
    if store.get_session(session_id) is None:
        return JSONResponse({"error": "session not found"}, status_code=404)
    if body.view not in ("grid", "loupe", "compare"):
        return JSONResponse({"error": "view must be grid|loupe|compare"}, status_code=400)
    payload = store.set_state(session_id, body.current_pid, body.view, body.selected_pids, body.sort_mode)
    return payload or {}
