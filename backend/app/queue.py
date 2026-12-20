"""Dispatch pipeline jobs either to Celery or an in-process thread pool.

This keeps the API endpoints identical regardless of execution backend: a
handler calls :func:`enqueue` or :func:`enqueue_resume` and returns at once.
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

from .config import get_settings
from .models import VoicePart

_executor: ThreadPoolExecutor | None = None


def _get_executor() -> ThreadPoolExecutor:
    global _executor
    if _executor is None:
        _executor = ThreadPoolExecutor(max_workers=2, thread_name_prefix="pipeline")
    return _executor


def enqueue(job_id: str) -> None:
    """Schedule the OMR pipeline for ``job_id`` without blocking the request."""
    if get_settings().use_celery:
        from .celery_app import run_pipeline_task

        run_pipeline_task.delay(job_id)
    else:
        from .pipeline.runner import run_pipeline

        _get_executor().submit(run_pipeline, job_id)


def enqueue_resume(job_id: str, voice_by_part: dict[str, VoicePart]) -> None:
    """Schedule the rest of the pipeline once the user has confirmed the voices."""
    if get_settings().use_celery:
        from .celery_app import resume_pipeline_task

        resume_pipeline_task.delay(
            job_id, {part: voice.value for part, voice in voice_by_part.items()}
        )
    else:
        from .pipeline.runner import resume_after_correction

        _get_executor().submit(resume_after_correction, job_id, voice_by_part)
