"""Upload intake and background processing of a job (one event's batch of photos)."""
from __future__ import annotations

import json
import logging
import shutil
import threading
import unicodedata
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import BinaryIO, Protocol

from PIL import Image

from ..ingest import IMAGE_EXTS
from ..output import write_preview
from ..pipeline import score_paths
from ..vision import FaceDetector
from .files import display_name, safe_filename
from .settings import Settings
from .store import FrameRecord, Job, Store

logger = logging.getLogger("shotsift.jobs")

CHUNK = 1024 * 1024
PREVIEW_MAX = 1280
FAILED_MESSAGE = "Processing failed. Check the server log."


class Upload(Protocol):
    filename: str | None
    file: BinaryIO


class UploadError(Exception):
    def __init__(self, status_code: int, detail: str) -> None:
        super().__init__(detail)
        self.status_code = status_code
        self.detail = detail


def clean_job_name(raw: str) -> str:
    name = "".join(ch for ch in (raw or "") if unicodedata.category(ch)[0] != "C").strip()[:120]
    return name or "Event " + datetime.now(UTC).strftime("%Y-%m-%d %H:%M")


class JobService:
    def __init__(self, settings: Settings, store: Store) -> None:
        self.settings = settings
        self.store = store
        self._lock = threading.Lock()
        self._detector: FaceDetector | None = None

    def job_dir(self, job_id: str) -> Path:
        return self.settings.jobs_dir / job_id

    # intake ---------------------------------------------------------------
    def ingest(self, name: str, uploads: list[Upload]) -> Job:
        if not uploads:
            raise UploadError(400, "Choose at least one photo.")
        if len(uploads) > self.settings.max_files:
            raise UploadError(400, f"Too many files: {len(uploads)} (limit {self.settings.max_files}).")
        job_id = uuid.uuid4().hex
        originals = self.job_dir(job_id) / "originals"
        originals.mkdir(parents=True)
        manifest = []
        try:
            for index, upload in enumerate(uploads):
                original = display_name(upload.filename or "")
                stored = f"{index:04d}_{safe_filename(original)}"
                self._save_one(upload, original, originals / stored)
                manifest.append({"stored": stored, "original": original})
        except Exception:
            shutil.rmtree(self.job_dir(job_id), ignore_errors=True)
            raise
        (self.job_dir(job_id) / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
        return self.store.create_job(clean_job_name(name), len(manifest), job_id=job_id)

    def _save_one(self, upload: Upload, original: str, dest: Path) -> None:
        if Path(original).suffix.lower() not in IMAGE_EXTS:
            raise UploadError(415, f"{original}: unsupported file type. Use JPEG, PNG, TIFF or WebP.")
        limit = self.settings.max_upload_mb * 1024 * 1024
        written = 0
        with dest.open("wb") as out:
            while chunk := upload.file.read(CHUNK):
                written += len(chunk)
                if written > limit:
                    raise UploadError(413, f"{original} is larger than {self.settings.max_upload_mb} MB.")
                out.write(chunk)
        try:
            with Image.open(dest) as img:
                img.verify()
        except Exception:
            raise UploadError(415, f"{original} is not a readable image.") from None

    # processing -----------------------------------------------------------
    def _face_detector(self) -> FaceDetector:
        if self._detector is None:
            self._detector = FaceDetector()
        return self._detector

    def process(self, job_id: str) -> None:
        with self._lock:
            try:
                self._process(job_id)
            except Exception:
                logger.exception("job %s failed", job_id)
                if self.store.get_job(job_id) is not None:
                    self.store.set_status(job_id, "failed", FAILED_MESSAGE)
            if self.store.get_job(job_id) is None:  # deleted while processing
                shutil.rmtree(self.job_dir(job_id), ignore_errors=True)

    def _process(self, job_id: str) -> None:
        self.store.set_status(job_id, "processing")
        root = self.job_dir(job_id)
        manifest = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
        names = {m["stored"]: m["original"] for m in manifest}
        paths = [str(root / "originals" / m["stored"]) for m in manifest]
        result = score_paths(paths, detector=self._face_detector())
        records = []
        for s in result.scored:
            stored = Path(s.frame.path).name
            has_preview = write_preview(Path(s.frame.path), root / "previews" / (stored + ".jpg"),
                                        PREVIEW_MAX, PREVIEW_MAX)
            records.append(FrameRecord(
                original_name=names[stored], stored_name=stored, burst_id=s.burst_id,
                focus_score=round(s.focus_score, 2), black_clip=round(s.black_clip, 4),
                white_clip=round(s.white_clip, 4), blink=s.blink, face_count=len(s.faces),
                keeper_score=round(s.keeper_score, 4), star_rating=s.star_rating,
                is_best=s.is_burst_best, has_preview=has_preview,
                captured_at=s.frame.captured_at.isoformat() if s.frame.captured_at else None,
            ))
        self.store.save_results(job_id, records, result.summary())
        logger.info("job %s done: %d frames, %d bursts", job_id, len(records), len(result.bursts))

    def preview_path(self, job_id: str, frame: FrameRecord) -> Path:
        return self.job_dir(job_id) / "previews" / (frame.stored_name + ".jpg")

    def delete(self, job_id: str) -> bool:
        existed = self.store.delete_job(job_id)
        shutil.rmtree(self.job_dir(job_id), ignore_errors=True)
        return existed
