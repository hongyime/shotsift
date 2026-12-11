"""Finish/Restore API (SPEC C2/T17): moves rejects to _rejected/, reversible (V1/V2)."""

from __future__ import annotations

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from ...library.moves import MovesError, finish, restore

router = APIRouter()


@router.post("/api/sessions/{session_id}/finish")
def do_finish(request: Request, session_id: int):
    store = request.app.state.store
    if store.get_session(session_id) is None:
        return JSONResponse({"error": "session not found"}, status_code=404)
    if not request.app.state.finish_lock.acquire(blocking=False):
        return JSONResponse({"error": "a Finish/Restore is already running"}, status_code=409)
    try:
        result = finish(store, session_id, store.all_photos(session_id))
    except MovesError as exc:
        return JSONResponse({"error": str(exc)}, status_code=400)
    finally:
        request.app.state.finish_lock.release()
    return result


@router.post("/api/sessions/{session_id}/restore")
def do_restore(request: Request, session_id: int):
    store = request.app.state.store
    if store.get_session(session_id) is None:
        return JSONResponse({"error": "session not found"}, status_code=404)
    if not request.app.state.finish_lock.acquire(blocking=False):
        return JSONResponse({"error": "a Finish/Restore is already running"}, status_code=409)
    try:
        result = restore(store, session_id)
    except OSError as exc:
        return JSONResponse({"error": str(exc)}, status_code=400)
    finally:
        request.app.state.finish_lock.release()
    return result
