"""ChoirParts FastAPI application.

Everything but the health check needs a signed-in person (see ``auth``), and
a song and its files are for the person who uploaded it and the admins.

Endpoints:
    /api/auth/*                      - sign up, in and out (``auth``).
    /api/admin/*                     - the admin portal (``admin``).
    POST /api/upload                 - accept a score (PDF, image or sol-fa text), enqueue the pipeline.
    GET  /api/jobs                   - the signed-in person's songs.
    GET  /api/jobs/{job_id}          - poll job status / stage / results.
    POST /api/jobs/{job_id}/corrections - submit manual voice-label fixes.
    POST /api/jobs/{job_id}/practice - add time just spent listening to a part.
    GET  /files/{key}                - serve artefacts kept on local storage.
"""
from __future__ import annotations

import mimetypes
import shutil
import uuid
from pathlib import Path, PurePosixPath
from typing import Iterator

from fastapi import Depends, FastAPI, File, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, Response, StreamingResponse

from . import __version__, admin, auth, practice
from .auth import current_user
from .config import get_settings
from .jobs import get_job_store
from .models import (
    STAGE_ORDER,
    CorrectionRequest,
    Job,
    JobStatus,
    JobSummary,
    PracticeReport,
    Stage,
    UploadResponse,
    User,
)
from .pipeline.synth import SOUNDS
from .queue import enqueue, enqueue_resume
from .storage import LocalStorage, get_storage

settings = get_settings()

app = FastAPI(title="ChoirParts API", version=__version__)
# Other sites may read the health check. They cannot act as a signed-in
# person: credentials are not allowed across sites, and the session cookie is
# not sent with another site's requests in the first place.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(auth.router)
app.include_router(admin.router)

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


def _job_for(job_id: str, user: User) -> Job:
    """A song the person may see: their own, or any song for an admin.

    Someone else's song is reported as missing, not as forbidden, so ids
    cannot be probed.
    """
    job = get_job_store().get(job_id)
    if job is None or not (user.is_admin or job.user_id == user.id):
        raise HTTPException(status_code=404, detail="Job not found")
    return job


@app.post("/api/upload", response_model=UploadResponse)
def upload(
    file: UploadFile = File(...), user: User = Depends(current_user)
) -> UploadResponse:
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
        user_id=user.id,
        status=JobStatus.QUEUED,
        stage=Stage.UPLOADING,
        filename=filename,
        progress=1.0,
    )
    get_job_store().save(job)

    enqueue(job_id)
    return UploadResponse(job_id=job_id, status=job.status, stage=job.stage)


@app.get("/api/jobs", response_model=list[JobSummary])
def my_jobs(user: User = Depends(current_user)) -> list[JobSummary]:
    return [JobSummary.of(job) for job in get_job_store().list_jobs(user.id)]


@app.get("/api/jobs/{job_id}", response_model=Job)
def get_job(job_id: str, user: User = Depends(current_user)) -> Job:
    return _job_for(job_id, user)


@app.post("/api/jobs/{job_id}/practice")
def report_practice(
    job_id: str, body: PracticeReport, user: User = Depends(current_user)
) -> dict:
    _job_for(job_id, user)
    if body.sound not in SOUNDS:
        raise HTTPException(status_code=400, detail="Unknown sound")
    practice.record(user.id, job_id, body.voice.value, body.sound, body.seconds)
    return {"status": "ok"}


@app.post("/api/jobs/{job_id}/corrections", response_model=Job)
def submit_corrections(
    job_id: str, body: CorrectionRequest, user: User = Depends(current_user)
) -> Job:
    store = get_job_store()
    job = _job_for(job_id, user)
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
def serve_file(key: str, request: Request, user: User = Depends(current_user)) -> Response:
    # Every stored file sits under its song's id.
    _job_for(key.split("/", 1)[0], user)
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
