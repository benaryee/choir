"""Practice time: how long each person has listened to each part of each song.

The player reports the seconds it has just played; they are added up per
person, song, part, sound and day. That is all the admin portal and a
person's own page need, and it stays small however long people practise.
"""
from __future__ import annotations

import time
from datetime import datetime, timedelta, timezone

from . import db

# One report covers at most this much listening: the player reports several
# times a minute, so anything longer is a mistake or made up.
_MAX_REPORT_SECONDS = 120.0


def _day(when: float) -> str:
    return datetime.fromtimestamp(when, timezone.utc).strftime("%Y-%m-%d")


def record(user_id: int, job_id: str, voice: str, sound: str, seconds: float) -> None:
    seconds = min(float(seconds), _MAX_REPORT_SECONDS)
    if seconds <= 0:
        return
    now = time.time()
    with db.writing() as conn:
        conn.execute(
            "INSERT INTO practice (user_id, job_id, voice, sound, day, seconds, updated_at)"
            " VALUES (?, ?, ?, ?, ?, ?, ?)"
            " ON CONFLICT (user_id, job_id, voice, sound, day)"
            " DO UPDATE SET seconds = seconds + excluded.seconds, updated_at = excluded.updated_at",
            (user_id, job_id, voice, sound, _day(now), seconds, now),
        )


def week_start() -> str:
    """The day seven days of practice are counted from, today included."""
    return (datetime.now(timezone.utc) - timedelta(days=6)).strftime("%Y-%m-%d")


def totals(user_id: int) -> dict[str, float]:
    """Seconds one person has practised: in the last seven days, and ever."""
    with db.reading() as conn:
        row = conn.execute(
            "SELECT COALESCE(SUM(seconds), 0) AS total,"
            " COALESCE(SUM(CASE WHEN day >= ? THEN seconds END), 0) AS week"
            " FROM practice WHERE user_id = ?",
            (week_start(), user_id),
        ).fetchone()
    return {"week_seconds": row["week"], "total_seconds": row["total"]}
