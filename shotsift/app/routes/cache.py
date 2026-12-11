"""Cache admin API (SPEC C10/T32, V22): stats + clear derivative kinds only."""

from __future__ import annotations

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel

router = APIRouter()


class ClearBody(BaseModel):
    kind: str = "all"


@router.get("/api/cache/stats")
def cache_stats(request: Request):
    return request.app.state.cache.stats()


@router.post("/api/cache/clear")
def cache_clear(request: Request, body: ClearBody):
    if body.kind not in ("thumbs", "previews", "all"):
        return JSONResponse({"error": "kind must be thumbs|previews|all"}, status_code=400)
    return request.app.state.cache.clear(body.kind)
