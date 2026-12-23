"""Pipeline orchestrator.

Drives a job through every stage, persisting status after each step so the
frontend can poll progress:

    UPLOADING -> PROCESSING -> READING_SCORE -> (NEEDS_REVIEW?) ->
    GENERATING_AUDIO -> READY

The OMR MusicXML is written to ``output/<job_id>/score.musicxml`` so the job can
be resumed after the user confirms/fixes voice labels in the correction UI.

Everything the page needs to show the score (the parts, the timeline, the
sol-fa) is published on entering GENERATING_AUDIO, so a singer is reading the
music while its sound is still being made.
"""
from __future__ import annotations

import json
import logging
import threading
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from ..config import get_settings
from ..jobs import get_job_store
from ..models import (
    SATB,
    Job,
    JobStatus,
    OmrMethod,
    SoundTracks,
    Stage,
    Timeline,
    VoicePart,
)
from ..storage import get_storage
from . import omr as omr_mod
from . import solfa as solfa_mod
from .parts import Voices, extract_parts, read_voices, voice_notes
from .preprocess import preprocess_upload, write_thumbnail
from .solfa_pdf import write_solfa_pdf
from .synth import SOUNDS, synthesize

logger = logging.getLogger(__name__)


def _set(job_id: str, **fields):
    def mutate(job: Job):
        for key, value in fields.items():
            setattr(job, key, value)
    return get_job_store().update(job_id, mutate)


def _job_output_dir(job_id: str) -> Path:
    out = get_settings().output_dir / job_id
    out.mkdir(parents=True, exist_ok=True)
    return out


@contextmanager
def _failing_the_job(job_id: str) -> Iterator[None]:
    """Mark the job failed if anything inside goes wrong.

    The page shows ``error`` to the person who uploaded; the traceback is for
    whoever reads the server's log.
    """
    try:
        yield
    except Exception as exc:  # noqa: BLE001 - surface any stage failure to the UI
        logger.exception("Job %s failed", job_id)
        _set(job_id, status=JobStatus.FAILED, error=str(exc) or type(exc).__name__)


def run_pipeline(job_id: str) -> None:
    """Read the upload into a score, then render it. Stops at NEEDS_REVIEW
    when the reading was too unsure to go on without the user."""
    job = get_job_store().get(job_id)
    if job is None:
        return
    settings = get_settings()
    upload_path = settings.uploads_dir / job_id / job.filename

    with _failing_the_job(job_id):
        if solfa_mod.is_solfa_filename(job.filename):
            # Typed tonic sol-fa needs no reading engine: it is parsed straight
            # into a score.
            _set(job_id, status=JobStatus.RUNNING, stage=Stage.READING_SCORE, progress=0.3)
            text = upload_path.read_text(encoding="utf-8", errors="ignore")
            read = omr_mod.OmrResult(
                musicxml=solfa_mod.solfa_to_musicxml(text),
                confidence=1.0,
                method=OmrMethod.SOLFA,
            )
        else:
            read = _read_pages(job_id, upload_path)

        _save_score(job_id, read)

        # Too unsure to go on alone: show the user what was found and wait.
        if (
            read.method != OmrMethod.SAMPLE
            and read.confidence < settings.omr_manual_threshold
        ):
            _set(
                job_id,
                status=JobStatus.NEEDS_REVIEW,
                detected_parts=read_voices(read.musicxml).detected,
            )
            return

        _render(job_id)


def resume_after_correction(job_id: str, voice_by_part: dict[str, VoicePart]) -> None:
    """Carry on from NEEDS_REVIEW with the voices the user confirmed."""
    if get_job_store().get(job_id) is None:
        return
    with _failing_the_job(job_id):
        _set(job_id, status=JobStatus.RUNNING, stage=Stage.READING_SCORE, progress=1.0)
        _render(job_id, voice_overrides=voice_by_part)


def _read_pages(job_id: str, upload_path: Path) -> omr_mod.OmrResult:
    """Turn an uploaded PDF or image into tidy pages and read the music off them."""
    settings = get_settings()
    storage = get_storage()

    _set(job_id, status=JobStatus.RUNNING, stage=Stage.PROCESSING, progress=0.1)
    pages = preprocess_upload(
        upload_path,
        upload_path.name,
        settings.pages_dir / job_id,
        workers=settings.preprocess_workers,
        dpi=settings.pdf_render_dpi,
        noise_threshold=settings.denoise_noise_threshold,
    )
    page_urls = [
        storage.save_file(f"{job_id}/pages/page_{number:03d}.png", page)
        for number, page in enumerate(pages, start=1)
    ]
    thumb_urls = []
    for number, page in enumerate(pages, start=1):
        thumb = write_thumbnail(page, page.with_name(f"thumb_{number:03d}.jpg"))
        if thumb is not None:
            thumb_urls.append(storage.save_file(f"{job_id}/pages/{thumb.name}", thumb))
    _set(
        job_id,
        page_count=len(pages),
        page_image_urls=page_urls,
        page_thumb_urls=thumb_urls,
        progress=1.0,
    )

    _set(job_id, stage=Stage.READING_SCORE, progress=0.2)
    return omr_mod.run_omr(
        pages,
        settings,
        progress_cb=lambda done: _set(job_id, progress=0.2 + 0.8 * done),
    )


def _save_score(job_id: str, read: omr_mod.OmrResult) -> None:
    """Keep the score that was read, and tell the job where it is."""
    score_path = _job_output_dir(job_id) / "score.musicxml"
    score_path.write_text(read.musicxml, encoding="utf-8")
    score_url = get_storage().save_file(f"{job_id}/score.musicxml", score_path)

    def apply(job: Job):
        job.omr_method = read.method
        job.omr_confidence = read.confidence
        job.result.musicxml_url = score_url
        job.progress = 1.0
    get_job_store().update(job_id, apply)


def _render(job_id: str, voice_overrides: dict[str, VoicePart] | None = None) -> None:
    """Everything after the score exists: split the voices, make the audio and
    the sol-fa, and mark the job ready."""
    settings = get_settings()
    storage = get_storage()
    out_dir = _job_output_dir(job_id)
    musicxml = (out_dir / "score.musicxml").read_text(encoding="utf-8")

    # --- Stage: part extraction ---------------------------------------------
    voices = read_voices(musicxml, voice_overrides)
    extracted = extract_parts(
        voices, out_dir, choir_midi_program=settings.choir_midi_program
    )
    for path in extracted.musicxml_paths.values():
        storage.save_file(f"{job_id}/parts/{path.name}", path)

    # --- The score, on the page before its sound exists -----------------------
    solfa = _Solfa.of(job_id, voices)
    solfa_text_urls = solfa.write_text(out_dir) if solfa else {}
    notes_url = _save_notes(job_id, voices, out_dir)

    def score_ready(job: Job):
        job.result = job.result.model_copy(update=solfa_text_urls)
        job.result.notes_url = notes_url
        job.result.timeline = Timeline(
            measures=extracted.measure_offsets,
            tempo=extracted.tempo_map,
            length=extracted.length,
        )
        job.detected_parts = voices.detected
        job.stage = Stage.GENERATING_AUDIO
        job.progress = 0.1
    job = get_job_store().update(job_id, score_ready)

    # --- Stage: audio synthesis, and the sol-fa sheets beside it --------------
    title = Path(job.filename).stem.strip() if job and job.filename else ""
    with ThreadPoolExecutor(max_workers=1) as side:
        sheets = side.submit(solfa.write_sheets, out_dir, title or "Score") if solfa else None
        sounds = _render_sounds(job_id, extracted.midi_paths, out_dir)
        sheet_urls = sheets.result() if sheets else {}

    def finalize(job: Job):
        job.result = job.result.model_copy(update=sheet_urls)
        job.result.sounds = sounds
        job.stage = Stage.READY
        job.status = JobStatus.SUCCEEDED
        job.progress = 1.0
    get_job_store().update(job_id, finalize)


def _save_notes(job_id: str, voices: Voices, out_dir: Path) -> str | None:
    """Keep every voice's notes where the page can fetch them."""
    try:
        notes = voice_notes(voices)
    except Exception:  # noqa: BLE001 - only the trial player needs them
        logger.exception("Could not list the notes of job %s", job_id)
        return None
    path = out_dir / "notes.json"
    path.write_text(json.dumps(notes, separators=(",", ":")), encoding="utf-8")
    return get_storage().save_file(f"{job_id}/notes.json", path)


def publish_notes(job_id: str) -> bool:
    """Give a song made before the notes were kept its ``notes_url``.

    The voices are the ones the song was made with, as its detected parts
    record them. True if the notes were written.
    """
    job = get_job_store().get(job_id)
    score = get_settings().output_dir / job_id / "score.musicxml"
    if job is None or job.status != JobStatus.SUCCEEDED or not score.exists():
        return False
    told = {
        part.id: part.suggested_voice
        for part in job.detected_parts if part.suggested_voice is not None
    }
    voices = read_voices(score.read_text(encoding="utf-8"), told or None)
    url = _save_notes(job_id, voices, score.parent)
    if url is None:
        return False
    _set_result(job_id, notes_url=url)
    return True


def _set_result(job_id: str, **fields):
    def mutate(job: Job):
        for key, value in fields.items():
            setattr(job.result, key, value)
    return get_job_store().update(job_id, mutate)


def _render_sounds(
    job_id: str, midi_paths: dict[VoicePart, Path], out_dir: Path
) -> dict[str, SoundTracks]:
    """Render the piece in every sound on offer, all of them at once.

    Each sound is its own run of FluidSynth and ffmpeg processes, so two
    sounds side by side take about as long as the slower one alone.
    """
    settings = get_settings()
    storage = get_storage()
    heard = dict.fromkeys(SOUNDS, 0.0)
    lock = threading.Lock()

    def progress(sound: str, fraction: float) -> None:
        with lock:
            heard[sound] = fraction
            overall = sum(heard.values()) / len(heard)
        _set(job_id, progress=0.1 + 0.9 * overall)

    def render(sound: str) -> SoundTracks:
        folder = f"audio/{sound}"
        rendered = synthesize(
            midi_paths,
            out_dir / folder,
            settings,
            progress_cb=lambda fraction: progress(sound, fraction),
            sound=sound,
        )
        return SoundTracks(
            solo={
                voice.value: storage.save_file(f"{job_id}/{folder}/{mp3.name}", mp3)
                for voice, mp3 in rendered.solo.items()
            },
            practice={
                voice.value: storage.save_file(f"{job_id}/{folder}/{mp3.name}", mp3)
                for voice, mp3 in rendered.practice.items()
            },
        )

    with ThreadPoolExecutor(max_workers=len(SOUNDS)) as pool:
        tracks = dict(zip(SOUNDS, pool.map(render, SOUNDS)))
    return {sound: made for sound, made in tracks.items() if made.solo}


class _Solfa:
    """The piece as tonic sol-fa: the text the page shows, and printable sheets.

    Sol-fa is an extra: whatever cannot be written is left out, and the job
    still succeeds. Each ``write_*`` returns the ``JobResult`` fields that
    point at what it wrote.
    """

    def __init__(self, job_id: str, by_voice: dict[VoicePart, str], key_name: str):
        self.job_id = job_id
        self.by_voice = by_voice
        self.key_name = key_name

    @classmethod
    def of(cls, job_id: str, voices: Voices) -> "_Solfa | None":
        try:
            by_voice, key_name = solfa_mod.score_to_solfa(voices)
        except Exception:  # noqa: BLE001
            logger.exception("Could not write the sol-fa for job %s", job_id)
            return None
        return cls(job_id, by_voice, key_name) if by_voice else None

    def _keep(self, path: Path) -> str:
        return get_storage().save_file(f"{self.job_id}/solfa/{path.name}", path)

    def write_text(self, out_dir: Path) -> dict:
        """As text, which the sol-fa view on the page reads."""
        solfa_dir = out_dir / "solfa"
        solfa_dir.mkdir(parents=True, exist_ok=True)
        text_urls: dict[str, str] = {}
        for voice, text in self.by_voice.items():
            path = solfa_dir / f"part_{voice.value}.solfa"
            path.write_text(
                f"key: {self.key_name}\n\n{voice.value}: {text}\n", encoding="utf-8"
            )
            text_urls[voice.value] = self._keep(path)
        combined_path = solfa_dir / "score.solfa"
        combined_path.write_text(
            solfa_mod.combined_solfa_text(self.by_voice, self.key_name), encoding="utf-8"
        )
        return {"solfa": text_urls, "solfa_combined_url": self._keep(combined_path)}

    def write_sheets(self, out_dir: Path, title: str) -> dict:
        """As sheets a phone can open."""
        solfa_dir = out_dir / "solfa"
        try:
            sheet_urls: dict[str, str] = {}
            for voice, text in self.by_voice.items():
                path = solfa_dir / f"part_{voice.value}.pdf"
                write_solfa_pdf(
                    path, title, self.key_name, {"": text}, part=voice.value.capitalize()
                )
                sheet_urls[voice.value] = self._keep(path)
            sheet_path = solfa_dir / "score.pdf"
            write_solfa_pdf(
                sheet_path, title, self.key_name,
                {
                    voice.value[0].upper(): self.by_voice[voice]
                    for voice in SATB if voice in self.by_voice
                },
            )
            return {"solfa_pdf": sheet_urls, "solfa_combined_pdf_url": self._keep(sheet_path)}
        except Exception:  # noqa: BLE001 - the text downloads still work without the sheets
            logger.exception("Could not write the sol-fa sheets for job %s", self.job_id)
            return {}
