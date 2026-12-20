"""ChoirParts FastAPI application.

Endpoints:
    POST /api/upload                 - accept a score (PDF, image or sol-fa text), enqueue the pipeline.
    GET  /api/jobs/{job_id}          - poll job status / stage / results.
    POST /api/jobs/{job_id}/corrections - submit manual voice-label fixes.
    GET  /files/{key}                - serve artefacts kept on local storage.
"""
from __future__ import annotations

import mimetypes
import shutil
import uuid
from pathlib import Path, PurePosixPath
from typing import Iterator

from fastapi import FastAPI, File, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, Response, StreamingResponse

from . import __version__
from .config import get_settings
from .jobs import get_job_store
from .models import (
    STAGE_ORDER,
    CorrectionRequest,
    Job,
    JobStatus,
    Stage,
    UploadResponse,
)
from .queue import enqueue, enqueue_resume
from .storage import LocalStorage, get_storage

settings = get_settings()

app = FastAPI(title="ChoirParts API", version=__version__)
# The page is normally served from the same address as the API. This lets a
# frontend hosted elsewhere call it too; nothing here uses cookies.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

ALLOWED_SUFFIXES = {
    ".pdf", ".jpg", ".jpeg", ".png", ".tif", ".tiff", ".bmp",
    ".sol", ".solfa", ".txt",  # tonic sol-fa text input
}


def _safe_filename(name: str | None) -> str:
    """The name a browser sent, without any folders it came with.

    The upload is saved under this name, so "../../x" must not be able to
    climb out of the job's folder.
    """
    base = PurePosixPath((name or "").replace("\\", "/")).name
    return base if base not in ("", ".", "..") else "upload"


@app.get("/api/health")
def health() -> dict:
    return {"status": "ok", "stages": [s.value for s in STAGE_ORDER]}


@app.post("/api/upload", response_model=UploadResponse)
def upload(file: UploadFile = File(...)) -> UploadResponse:
    filename = _safe_filename(file.filename)
    suffix = Path(filename).suffix.lower()
    if suffix not in ALLOWED_SUFFIXES:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported file type '{suffix}'. Allowed: {sorted(ALLOWED_SUFFIXES)}",
        )

    job_id = uuid.uuid4().hex
    job_upload_dir = settings.uploads_dir / job_id
    job_upload_dir.mkdir(parents=True, exist_ok=True)
    dest = job_upload_dir / filename
    with dest.open("wb") as out:
        shutil.copyfileobj(file.file, out)

    # Store the original through the storage layer (S3 in prod, disk in dev).
    get_storage().save_file(f"{job_id}/original/{filename}", dest)

    job = Job(
        id=job_id,
        status=JobStatus.QUEUED,
        stage=Stage.UPLOADING,
        filename=filename,
        progress=1.0,
    )
    get_job_store().save(job)

    enqueue(job_id)
    return UploadResponse(job_id=job_id, status=job.status, stage=job.stage)


@app.get("/api/jobs/{job_id}", response_model=Job)
def get_job(job_id: str) -> Job:
    job = get_job_store().get(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found")
    return job


@app.post("/api/jobs/{job_id}/corrections", response_model=Job)
def submit_corrections(job_id: str, body: CorrectionRequest) -> Job:
    store = get_job_store()
    job = store.get(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found")
    if job.status != JobStatus.NEEDS_REVIEW:
        raise HTTPException(
            status_code=409, detail="Job is not awaiting manual correction"
        )

    # Marked as running before the worker is told, so the two never write the
    # job at the same moment.
    updated = store.update(job_id, lambda j: setattr(j, "status", JobStatus.RUNNING))
    enqueue_resume(job_id, {c.part_id: c.voice for c in body.corrections})
    return updated or job


def _requested_range(header: str, size: int) -> tuple[int, int] | None:
    """The first and last byte a ``Range`` header asks for, or None to send all.

    Only a single ``bytes=first-last`` range is honoured, which is all a media
    player sends. Raises 416 when the range starts beyond the end of the file.
    """
    unit, _, spec = header.partition("=")
    if unit.strip().lower() != "bytes" or "," in spec:
        return None
    first, dash, last = spec.strip().partition("-")
    try:
        if not dash:
            return None
        if first == "":
            # "-500" means the last 500 bytes.
            start, end = max(0, size - int(last)), size - 1
        else:
            start, end = int(first), min(int(last), size - 1) if last else size - 1
    except ValueError:
        return None
    if start >= size or end < start:
        raise HTTPException(
            status_code=416,
            detail="Requested range not satisfiable",
            headers={"Content-Range": f"bytes */{size}"},
        )
    return start, end


def _read_range(path: Path, start: int, length: int) -> Iterator[bytes]:
    with path.open("rb") as handle:
        handle.seek(start)
        while length > 0:
            chunk = handle.read(min(64 * 1024, length))
            if not chunk:
                break
            length -= len(chunk)
            yield chunk


@app.get("/files/{key:path}")
def serve_file(key: str, request: Request) -> Response:
    storage = get_storage()
    if not isinstance(storage, LocalStorage):
        raise HTTPException(status_code=404, detail="File serving disabled for S3 backend")
    path = storage.local_path(key).resolve()
    if not path.is_relative_to(storage.root.resolve()) or not path.is_file():
        raise HTTPException(status_code=404, detail="File not found")

    # Audio players ask for a file a piece at a time: it is how they jump to
    # another point in a track, and Safari will not play a file at all from a
    # server that cannot answer such a request.
    size = path.stat().st_size
    wanted = _requested_range(request.headers.get("range", ""), size)
    if wanted is None:
        return FileResponse(path, headers={"Accept-Ranges": "bytes"})
    start, end = wanted
    return StreamingResponse(
        _read_range(path, start, end - start + 1),
        status_code=206,
        media_type=mimetypes.guess_type(path.name)[0] or "application/octet-stream",
        headers={
            "Accept-Ranges": "bytes",
            "Content-Range": f"bytes {start}-{end}/{size}",
            "Content-Length": str(end - start + 1),
        },
    )
