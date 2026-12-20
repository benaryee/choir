"""Pipeline orchestrator.

Drives a job through every stage, persisting status after each step so the
frontend can poll progress:

    UPLOADING -> PROCESSING -> READING_SCORE -> (NEEDS_REVIEW?) ->
    GENERATING_AUDIO -> READY

The OMR MusicXML is written to ``output/<job_id>/score.musicxml`` so the job can
be resumed after the user confirms/fixes voice labels in the correction UI.
"""
from __future__ import annotations

import logging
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
from .parts import Voices, extract_parts, read_voices
from .preprocess import preprocess_upload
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
    _set(job_id, page_count=len(pages), page_image_urls=page_urls, progress=1.0)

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

    # --- Stage: audio synthesis ---------------------------------------------
    _set(job_id, stage=Stage.GENERATING_AUDIO, progress=0.1)
    sounds: dict[str, SoundTracks] = {}
    for turn, sound in enumerate(SOUNDS):
        folder = f"audio/{sound}"
        rendered = synthesize(
            extracted.midi_paths,
            out_dir / folder,
            settings,
            progress_cb=lambda pct, turn=turn: _set(
                job_id, progress=0.1 + 0.9 * (turn + pct) / len(SOUNDS)
            ),
            sound=sound,
        )
        tracks = SoundTracks(
            solo={
                voice.value: storage.save_file(f"{job_id}/{folder}/{mp3.name}", mp3)
                for voice, mp3 in rendered.solo.items()
            },
            practice={
                voice.value: storage.save_file(f"{job_id}/{folder}/{mp3.name}", mp3)
                for voice, mp3 in rendered.practice.items()
            },
        )
        if tracks.solo:
            sounds[sound] = tracks

    # --- Tonic sol-fa generation --------------------------------------------
    job = get_job_store().get(job_id)
    title = Path(job.filename).stem.strip() if job and job.filename else ""
    solfa_urls = _write_solfa(job_id, voices, title or "Score", out_dir)

    def finalize(job: Job):
        job.result = job.result.model_copy(update=solfa_urls)
        job.result.sounds = sounds
        job.result.timeline = Timeline(
            measures=extracted.measure_offsets,
            tempo=extracted.tempo_map,
            length=extracted.length,
        )
        job.detected_parts = voices.detected
        job.stage = Stage.READY
        job.status = JobStatus.SUCCEEDED
        job.progress = 1.0
    get_job_store().update(job_id, finalize)


def _write_solfa(job_id: str, voices: Voices, title: str, out_dir: Path) -> dict:
    """Write the piece as tonic sol-fa, per voice and all together.

    Returns the ``JobResult`` fields that point at what was written. Sol-fa is
    an extra: whatever cannot be written is left out, and the job still succeeds.
    """
    storage = get_storage()
    try:
        by_voice, key_name = solfa_mod.score_to_solfa(voices)
    except Exception:  # noqa: BLE001
        logger.exception("Could not write the sol-fa for job %s", job_id)
        return {}
    if not by_voice:
        return {}

    solfa_dir = out_dir / "solfa"
    solfa_dir.mkdir(parents=True, exist_ok=True)

    def keep(path: Path) -> str:
        return storage.save_file(f"{job_id}/solfa/{path.name}", path)

    # As text, which the sol-fa view on the page reads.
    text_urls: dict[str, str] = {}
    for voice, text in by_voice.items():
        path = solfa_dir / f"part_{voice.value}.solfa"
        path.write_text(f"key: {key_name}\n\n{voice.value}: {text}\n", encoding="utf-8")
        text_urls[voice.value] = keep(path)
    combined_path = solfa_dir / "score.solfa"
    combined_path.write_text(
        solfa_mod.combined_solfa_text(by_voice, key_name), encoding="utf-8"
    )
    urls: dict = {"solfa": text_urls, "solfa_combined_url": keep(combined_path)}

    # And as sheets a phone can open.
    try:
        sheet_urls: dict[str, str] = {}
        for voice, text in by_voice.items():
            path = solfa_dir / f"part_{voice.value}.pdf"
            write_solfa_pdf(path, title, key_name, {"": text}, part=voice.value.capitalize())
            sheet_urls[voice.value] = keep(path)
        sheet_path = solfa_dir / "score.pdf"
        write_solfa_pdf(
            sheet_path, title, key_name,
            {voice.value[0].upper(): by_voice[voice] for voice in SATB if voice in by_voice},
        )
        urls.update(solfa_pdf=sheet_urls, solfa_combined_pdf_url=keep(sheet_path))
    except Exception:  # noqa: BLE001 - the text downloads still work without the sheets
        logger.exception("Could not write the sol-fa sheets for job %s", job_id)
    return urls
