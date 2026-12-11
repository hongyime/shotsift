"""Actions API (SPEC C2/T11): rate/reject/clear, undo, accept-ai. AI never rates alone (V6)."""

from __future__ import annotations

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel

router = APIRouter()


class ActionBody(BaseModel):
    photo_ids: list[str]
    action: str
    value: int | None = None


@router.post("/api/sessions/{session_id}/actions")
def apply_action(request: Request, session_id: int, body: ActionBody):
    store = request.app.state.store
    if store.get_session(session_id) is None:
        return JSONResponse({"error": "session not found"}, status_code=404)
    try:
        photos = store.apply_action(session_id, body.photo_ids, body.action, body.value)
    except ValueError as exc:
        return JSONResponse({"error": str(exc)}, status_code=400)
    return {"photos": photos}


@router.post("/api/sessions/{session_id}/undo")
def undo(request: Request, session_id: int):
    store = request.app.state.store
    if store.get_session(session_id) is None:
        return JSONResponse({"error": "session not found"}, status_code=404)
    return {"photos": store.undo(session_id)}


@router.post("/api/sessions/{session_id}/accept-ai")
def accept_ai(request: Request, session_id: int):
    store = request.app.state.store
    if store.get_session(session_id) is None:
        return JSONResponse({"error": "session not found"}, status_code=404)
    return {"photos": store.accept_ai(session_id)}


@router.get("/api/sessions/{session_id}/actions/history")
def action_history(request: Request, session_id: int):
    store = request.app.state.store
    if store.get_session(session_id) is None:
        return JSONResponse({"error": "session not found"}, status_code=404)
    return {"batches": store.history(session_id)}


@router.post("/api/sessions/{session_id}/redo")
def redo(request: Request, session_id: int):
    store = request.app.state.store
    if store.get_session(session_id) is None:
        return JSONResponse({"error": "session not found"}, status_code=404)
    return {"photos": store.redo(session_id)}
