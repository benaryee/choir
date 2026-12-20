"""Job store: every song a person has uploaded, and how far along it is.

Jobs live in the app's database, so the API and the worker see the same
state, the page can poll a job while it is processed, and a song is still
there the next time its owner signs in.
"""
from __future__ import annotations

from typing import Callable, Optional

from . import db
from .models import Job


class JobStore:
    def get(self, job_id: str) -> Optional[Job]:
        with db.reading() as conn:
            row = conn.execute("SELECT data FROM jobs WHERE id = ?", (job_id,)).fetchone()
        return Job.model_validate_json(row["data"]) if row else None

    def save(self, job: Job) -> None:
        with db.writing() as conn:
            conn.execute(
                "INSERT INTO jobs (id, user_id, created_at, data) VALUES (?, ?, ?, ?)"
                " ON CONFLICT (id) DO UPDATE SET data = excluded.data",
                (job.id, job.user_id, job.created_at, job.model_dump_json()),
            )

    def update(self, job_id: str, mutate: Callable[[Job], None]) -> Optional[Job]:
        """Read a job, change it and write it back as one step, so two
        writers (the pipeline's threads, or the API and the worker) cannot
        undo each other's changes."""
        with db.writing() as conn:
            row = conn.execute("SELECT data FROM jobs WHERE id = ?", (job_id,)).fetchone()
            if row is None:
                return None
            job = Job.model_validate_json(row["data"])
            mutate(job)
            job.touch()
            conn.execute(
                "UPDATE jobs SET data = ? WHERE id = ?", (job.model_dump_json(), job_id)
            )
        return job

    def list_jobs(self, user_id: int | None = None) -> list[Job]:
        """One person's songs, or everyone's, newest first."""
        query = "SELECT data FROM jobs"
        args: tuple = ()
        if user_id is not None:
            query += " WHERE user_id = ?"
            args = (user_id,)
        with db.reading() as conn:
            rows = conn.execute(query + " ORDER BY created_at DESC", args).fetchall()
        return [Job.model_validate_json(row["data"]) for row in rows]


_store = JobStore()


def get_job_store() -> JobStore:
    return _store
