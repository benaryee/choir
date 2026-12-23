"""Pydantic schemas and job-state data structures."""
from __future__ import annotations

import time
from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field


class Stage(str, Enum):
    """Ordered pipeline stages surfaced to the UI progress bar."""

    UPLOADING = "uploading"
    PROCESSING = "processing"      # pre-processing: deskew/denoise/split
    READING_SCORE = "reading_score"  # OMR -> MusicXML
    GENERATING_AUDIO = "generating_audio"
    READY = "ready"


# Display order used by the frontend progress indicator.
STAGE_ORDER: list[Stage] = [
    Stage.UPLOADING,
    Stage.PROCESSING,
    Stage.READING_SCORE,
    Stage.GENERATING_AUDIO,
    Stage.READY,
]


class JobStatus(str, Enum):
    QUEUED = "queued"
    RUNNING = "running"
    NEEDS_REVIEW = "needs_review"  # manual correction UI required
    SUCCEEDED = "succeeded"
    FAILED = "failed"


class VoicePart(str, Enum):
    SOPRANO = "soprano"
    ALTO = "alto"
    TENOR = "tenor"
    BASS = "bass"
    FULL = "full"


# The four singing voices, in the order a score prints them from the top.
SATB: tuple[VoicePart, ...] = (
    VoicePart.SOPRANO,
    VoicePart.ALTO,
    VoicePart.TENOR,
    VoicePart.BASS,
)


class OmrMethod(str, Enum):
    AUDIVERIS = "audiveris"
    CLAUDE_VISION = "claude_vision"  # staff pages read by Claude
    SAMPLE = "sample"
    SOLFA = "solfa"  # input was a tonic sol-fa file; no OMR needed
    CLAUDE_SOLFA = "claude_solfa"  # sol-fa page images transcribed by Claude


class DetectedPart(BaseModel):
    """A voice part detected during OMR, used by the manual correction UI."""

    id: str
    label: str                 # detected label e.g. "Soprano"
    suggested_voice: Optional[VoicePart] = None
    confidence: float = 0.0


class SoundTracks(BaseModel):
    """The piece rendered in one sound, as voice -> mp3 url."""

    # A voice on its own; "full" is the whole choir.
    solo: dict[str, str] = Field(default_factory=dict)
    # A voice in front of the others: what the player plays for that part.
    practice: dict[str, str] = Field(default_factory=dict)


class Timeline(BaseModel):
    """Where the music is at a given moment, so the player can follow the score.

    Positions are in quarter notes from the start of the piece.
    """

    measures: list[float] = Field(default_factory=list)  # where each bar starts
    tempo: list[tuple[float, float]] = Field(default_factory=list)  # (position, bpm)
    length: float = 0.0  # where the last bar ends


class JobResult(BaseModel):
    musicxml_url: Optional[str] = None
    sounds: dict[str, SoundTracks] = Field(default_factory=dict)  # "voice" | "piano"
    timeline: Optional[Timeline] = None
    # Every voice's notes (see ``parts.voice_notes``), for the player that
    # plays them in the browser instead of streaming rendered audio.
    notes_url: Optional[str] = None
    solfa: dict[str, str] = Field(default_factory=dict)  # voice -> solfa text url
    solfa_combined_url: Optional[str] = None  # whole-piece labelled sol-fa
    solfa_pdf: dict[str, str] = Field(default_factory=dict)  # voice -> sol-fa sheet (PDF) url
    solfa_combined_pdf_url: Optional[str] = None  # whole-piece sol-fa sheet (PDF)


class Job(BaseModel):
    id: str
    user_id: Optional[int] = None  # whose song this is
    status: JobStatus = JobStatus.QUEUED
    stage: Stage = Stage.UPLOADING
    progress: float = 0.0  # 0..1 within current stage
    filename: str = ""
    page_count: int = 0
    omr_method: Optional[OmrMethod] = None
    omr_confidence: Optional[float] = None
    detected_parts: list[DetectedPart] = Field(default_factory=list)
    page_image_urls: list[str] = Field(default_factory=list)
    # Small pictures of the same pages, for the page to show while it waits.
    page_thumb_urls: list[str] = Field(default_factory=list)
    result: JobResult = Field(default_factory=JobResult)
    error: Optional[str] = None
    created_at: float = Field(default_factory=time.time)
    updated_at: float = Field(default_factory=time.time)

    def touch(self) -> None:
        self.updated_at = time.time()


class UploadResponse(BaseModel):
    job_id: str
    status: JobStatus
    stage: Stage


class PartCorrection(BaseModel):
    part_id: str
    voice: VoicePart


class CorrectionRequest(BaseModel):
    corrections: list[PartCorrection]


class User(BaseModel):
    """An account, as the person themselves and the admin portal see it."""

    id: int
    name: str
    phone: str
    is_admin: bool = False
    is_active: bool = True
    signup_code: str = ""
    created_at: float = 0.0
    last_seen_at: Optional[float] = None


class SignupRequest(BaseModel):
    name: str
    phone: str
    password: str
    code: str


class LoginRequest(BaseModel):
    phone: str
    password: str


class PasswordChange(BaseModel):
    current: str
    new: str


class PracticeReport(BaseModel):
    """Time just spent listening to one part of a song."""

    voice: VoicePart
    sound: str
    seconds: float


class JobSummary(BaseModel):
    """A song as a list shows it."""

    id: str
    filename: str
    status: JobStatus
    stage: Stage
    created_at: float
    omr_method: Optional[OmrMethod] = None
    page_count: int = 0
    error: Optional[str] = None
    owner: Optional[str] = None  # filled in for the admin portal only

    @classmethod
    def of(cls, job: Job, owner: Optional[str] = None) -> "JobSummary":
        return cls(
            id=job.id,
            filename=job.filename,
            status=job.status,
            stage=job.stage,
            created_at=job.created_at,
            omr_method=job.omr_method,
            page_count=job.page_count,
            error=job.error,
            owner=owner,
        )


class ActiveChange(BaseModel):
    active: bool
