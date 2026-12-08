"""FastAPI application factory.

Run: uvicorn --factory src.web.app:create_app --host 0.0.0.0 --port 8080
"""
from __future__ import annotations

import hashlib
import hmac
import logging
import os
import re
import shutil
import tempfile
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated, Any

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    FastAPI,
    File,
    Form,
    HTTPException,
    Query,
    Request,
    Response,
    UploadFile,
)
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, StrictInt
from starlette.background import BackgroundTask

from .. import __version__
from .export import build_export_zip, build_photo_export, export_folder_name
from .files import safe_filename
from .jobs import JobService, UploadError
from .settings import Settings
from .store import FrameRecord, Job, Store

logger = logging.getLogger("shotsift.web")

STATIC_DIR = Path(__file__).with_name("static")
SESSION_COOKIE = "shotsift_session"
JOB_ID = re.compile(r"[0-9a-f]{32}")
SECURITY_HEADERS = {
    "Content-Security-Policy": (
        "default-src 'self'; img-src 'self' data: blob:; style-src 'self'; script-src 'self'; "
        "connect-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; "
        "form-action 'self'"
    ),
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
}


class SessionIn(BaseModel):
    token: str = Field(max_length=512)


class RatingIn(BaseModel):
    rating: Annotated[StrictInt, Field(ge=0, le=5)] | None


def _session_value(token: str) -> str:
    return hmac.new(token.encode(), b"shotsift-session-v1", hashlib.sha256).hexdigest()


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings.from_env()
    store = Store(settings.db_path)
    service = JobService(settings, store)

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        settings.jobs_dir.mkdir(parents=True, exist_ok=True)
        store.init()
        shutil.rmtree(settings.tmp_dir, ignore_errors=True)  # leftovers from an interrupted export
        recovered = store.fail_interrupted()
        if recovered:
            logger.warning("marked %d interrupted job(s) as failed", recovered)
        yield

    app = FastAPI(title="ShotSift", version=__version__, lifespan=lifespan,
                  docs_url=None, redoc_url=None)
    app.state.settings = settings
    app.state.store = store
    app.state.jobs = service

    @app.middleware("http")
    async def security_headers(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        response = await call_next(request)
        for key, value in SECURITY_HEADERS.items():
            response.headers.setdefault(key, value)
        return response

    # auth -----------------------------------------------------------------
    def is_authenticated(request: Request) -> bool:
        token = settings.access_token
        if not token:
            return True
        auth = request.headers.get("authorization", "")
        if auth[:7].lower() == "bearer " and hmac.compare_digest(auth[7:].strip().encode(), token.encode()):
            return True
        cookie = request.cookies.get(SESSION_COOKIE, "")
        return hmac.compare_digest(cookie.encode(), _session_value(token).encode())

    def require_auth(request: Request) -> None:
        if not is_authenticated(request):
            raise HTTPException(401, "Sign in required.", headers={"WWW-Authenticate": "Bearer"})

    @app.get("/api/session", tags=["session"])
    def get_session(request: Request) -> dict[str, bool]:
        return {"auth_required": bool(settings.access_token), "authenticated": is_authenticated(request)}

    @app.post("/api/session", status_code=204, tags=["session"])
    def create_session(body: SessionIn, request: Request, response: Response) -> None:
        token = settings.access_token
        if token and not hmac.compare_digest(body.token.encode(), token.encode()):
            raise HTTPException(401, "Wrong access token.")
        if token:
            response.set_cookie(SESSION_COOKIE, _session_value(token), httponly=True, samesite="strict",
                                secure=request.url.scheme == "https", max_age=14 * 24 * 3600, path="/")

    @app.delete("/api/session", status_code=204, tags=["session"])
    def delete_session(response: Response) -> None:
        response.delete_cookie(SESSION_COOKIE, path="/", httponly=True, samesite="strict")

    # ops ------------------------------------------------------------------
    @app.get("/healthz", tags=["ops"])
    def healthz() -> dict[str, str]:
        return {"status": "ok", "version": __version__}

    @app.get("/readyz", tags=["ops"])
    def readyz() -> JSONResponse:
        data_ok = settings.jobs_dir.is_dir() and os.access(settings.jobs_dir, os.W_OK)
        ready = data_ok and store.ping()
        return JSONResponse({"status": "ready" if ready else "not ready"}, status_code=200 if ready else 503)

    # jobs -----------------------------------------------------------------
    api = APIRouter(prefix="/api/jobs", tags=["jobs"], dependencies=[Depends(require_auth)])

    def job_or_404(job_id: str) -> Job:
        job = store.get_job(job_id) if JOB_ID.fullmatch(job_id) else None
        if job is None:
            raise HTTPException(404, "Event not found.")
        return job

    def frame_or_404(job_id: str, frame_id: int) -> FrameRecord:
        job_or_404(job_id)
        frame = store.get_frame(job_id, frame_id)
        if frame is None:
            raise HTTPException(404, "Frame not found.")
        return frame

    def frame_json(job_id: str, frame: FrameRecord) -> dict[str, Any]:
        data = frame.to_dict()
        data["preview_url"] = (f"/api/jobs/{job_id}/frames/{frame.id}/preview"
                               if frame.has_preview else None)
        return data

    @api.get("")
    def list_jobs() -> list[dict[str, Any]]:
        return [j.to_dict() for j in store.list_jobs()]

    @api.post("", status_code=202)
    def create_job(
        background: BackgroundTasks,
        files: Annotated[list[UploadFile], File(description="Photos for one event")],
        name: Annotated[str, Form(max_length=500)] = "",
    ) -> dict[str, str]:
        try:
            job = service.ingest(name, files)
        except UploadError as exc:
            raise HTTPException(exc.status_code, exc.detail) from None
        background.add_task(service.process, job.id)
        return {"id": job.id, "status": job.status}

    @api.get("/{job_id}")
    def get_job(job_id: str) -> dict[str, Any]:
        return job_or_404(job_id).to_dict()

    @api.delete("/{job_id}", status_code=204)
    def delete_job(job_id: str) -> None:
        job_or_404(job_id)
        service.delete(job_id)

    @api.get("/{job_id}/frames")
    def list_frames(job_id: str) -> list[dict[str, Any]]:
        job_or_404(job_id)
        return [frame_json(job_id, f) for f in store.list_frames(job_id)]

    @api.patch("/{job_id}/frames/{frame_id}")
    def set_rating(job_id: str, frame_id: int, body: RatingIn) -> dict[str, Any]:
        frame_or_404(job_id, frame_id)
        updated = store.set_override(job_id, frame_id, body.rating)
        if updated is None:
            raise HTTPException(404, "Frame not found.")
        return frame_json(job_id, updated)

    @api.get("/{job_id}/frames/{frame_id}/preview", response_class=FileResponse)
    def preview(job_id: str, frame_id: int) -> FileResponse:
        frame = frame_or_404(job_id, frame_id)
        path = service.preview_path(job_id, frame)
        if not frame.has_preview or not path.is_file():
            raise HTTPException(404, "Preview not available.")
        return FileResponse(path, media_type="image/jpeg", headers={"Cache-Control": "private, max-age=3600"})

    @api.get("/{job_id}/export.zip", response_class=Response)
    def export(job_id: str) -> Response:
        job = job_or_404(job_id)
        if job.status != "done":
            raise HTTPException(409, "Event is not finished processing.")
        data = build_export_zip(job, store.list_frames(job_id))
        filename = "shotsift-" + safe_filename(job.name.replace(" ", "-")) + "-xmp.zip"
        return Response(data, media_type="application/zip",
                        headers={"Content-Disposition": f'attachment; filename="{filename}"'})

    @api.get("/{job_id}/export-photos.zip", response_class=FileResponse)
    def export_photos(
        job_id: str,
        min_rating: Annotated[int, Query(ge=0, le=5, description="Include photos rated at least this")] = 3,
    ) -> FileResponse:
        job = job_or_404(job_id)
        if job.status != "done":
            raise HTTPException(409, "Event is not finished processing.")
        settings.tmp_dir.mkdir(parents=True, exist_ok=True)
        fd, tmp_name = tempfile.mkstemp(suffix=".zip", dir=settings.tmp_dir)
        os.close(fd)
        tmp = Path(tmp_name)
        try:
            count = build_photo_export(job, store.list_frames(job_id), service.job_dir(job_id) / "originals",
                                       tmp, min_rating)
        except Exception:
            tmp.unlink(missing_ok=True)
            raise
        if count == 0:
            tmp.unlink(missing_ok=True)
            raise HTTPException(409, f"No photos rated {min_rating} stars or higher.")
        filename = export_folder_name(job.name).replace(" ", "-") + f"-{min_rating}plus-photos.zip"
        return FileResponse(tmp, media_type="application/zip", filename=filename,
                            background=BackgroundTask(tmp.unlink, missing_ok=True))

    app.include_router(api)

    # UI -------------------------------------------------------------------
    @app.get("/", include_in_schema=False)
    def index() -> FileResponse:
        return FileResponse(STATIC_DIR / "index.html", headers={"Cache-Control": "no-cache"})

    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
    return app
