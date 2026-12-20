"""The admin portal's view of the app: who has joined, what they have
uploaded and how much they practise."""
from __future__ import annotations

import time

from fastapi import APIRouter, Depends, HTTPException

from . import accounts, db, practice
from .auth import admin_user
from .jobs import get_job_store
from .models import ActiveChange, Job, JobSummary, User

router = APIRouter(prefix="/api/admin", dependencies=[Depends(admin_user)])

_WEEK_SECONDS = 7 * 86400


def _names() -> dict[int, str]:
    with db.reading() as conn:
        return {row["id"]: row["name"] for row in conn.execute("SELECT id, name FROM users")}


def _people() -> list[dict]:
    """Every account with what it has done, newest first."""
    with db.reading() as conn:
        rows = conn.execute(
            "SELECT users.*,"
            " (SELECT COUNT(*) FROM jobs WHERE jobs.user_id = users.id) AS songs,"
            " (SELECT COALESCE(SUM(seconds), 0) FROM practice WHERE practice.user_id = users.id)"
            "   AS total_seconds,"
            " (SELECT COALESCE(SUM(seconds), 0) FROM practice"
            "   WHERE practice.user_id = users.id AND day >= ?) AS week_seconds"
            " FROM users ORDER BY created_at DESC",
            (practice.week_start(),),
        ).fetchall()
    return [
        {
            "user": accounts.user_from_row(row),
            "songs": row["songs"],
            "total_seconds": row["total_seconds"],
            "week_seconds": row["week_seconds"],
        }
        for row in rows
    ]


@router.get("/overview")
def overview() -> dict:
    """The numbers at the top of the portal, and what happened lately."""
    now = time.time()
    names = _names()
    people = _people()
    jobs = get_job_store().list_jobs()
    with db.reading() as conn:
        practised = conn.execute(
            "SELECT practice.*, jobs.data AS job FROM practice"
            " JOIN jobs ON jobs.id = practice.job_id"
            " ORDER BY practice.updated_at DESC LIMIT 30"
        ).fetchall()

    activity = [
        {"at": person["user"].created_at, "who": person["user"].name, "what": "joined",
         "detail": person["user"].signup_code}
        for person in people[:30]
    ]
    activity += [
        {"at": job.created_at, "who": names.get(job.user_id, "?"), "what": "uploaded",
         "detail": job.filename, "job_id": job.id, "status": job.status.value}
        for job in jobs[:30]
    ]
    activity += [
        {"at": row["updated_at"], "who": names.get(row["user_id"], "?"), "what": "practised",
         "detail": Job.model_validate_json(row["job"]).filename, "job_id": row["job_id"],
         "voice": row["voice"], "sound": row["sound"], "seconds": row["seconds"]}
        for row in practised
    ]
    activity.sort(key=lambda item: item["at"], reverse=True)

    return {
        "members": len(people),
        "new_members_week": sum(p["user"].created_at > now - _WEEK_SECONDS for p in people),
        "active_week": sum(p["week_seconds"] > 0 for p in people),
        "songs": len(jobs),
        "songs_week": sum(job.created_at > now - _WEEK_SECONDS for job in jobs),
        "practice_week_seconds": sum(p["week_seconds"] for p in people),
        "practice_total_seconds": sum(p["total_seconds"] for p in people),
        "activity": activity[:40],
    }


@router.get("/users")
def users() -> list[dict]:
    return _people()


def _existing(user_id: int) -> User:
    user = accounts.get_user(user_id)
    if user is None:
        raise HTTPException(status_code=404, detail="No such person")
    return user


@router.get("/users/{user_id}")
def user_detail(user_id: int) -> dict:
    """One person: their songs, and their practice song by song and part by part."""
    user = _existing(user_id)
    jobs = get_job_store().list_jobs(user_id)
    titles = {job.id: job.filename for job in get_job_store().list_jobs()}
    with db.reading() as conn:
        rows = conn.execute(
            "SELECT job_id, voice, sound, SUM(seconds) AS seconds, MAX(day) AS last_day"
            " FROM practice WHERE user_id = ? GROUP BY job_id, voice, sound"
            " ORDER BY last_day DESC, seconds DESC",
            (user_id,),
        ).fetchall()
    return {
        "user": user,
        "practice": practice.totals(user_id),
        "songs": [JobSummary.of(job) for job in jobs],
        "practised": [
            {"job_id": row["job_id"], "song": titles.get(row["job_id"], "?"), "voice": row["voice"],
             "sound": row["sound"], "seconds": row["seconds"], "last_day": row["last_day"]}
            for row in rows
        ],
    }


@router.post("/users/{user_id}/reset-password")
def reset_password(user_id: int) -> dict:
    """Give someone who forgot theirs a new password to be passed on to them.

    It is shown once, here, and not kept anywhere.
    """
    _existing(user_id)
    return {"password": accounts.reset_password(user_id)}


@router.post("/users/{user_id}/active")
def set_active(user_id: int, body: ActiveChange, admin: User = Depends(admin_user)) -> User:
    if user_id == admin.id:
        raise HTTPException(status_code=400, detail="You cannot turn off your own account.")
    _existing(user_id)
    accounts.set_active(user_id, body.active)
    return _existing(user_id)


@router.get("/songs")
def songs() -> list[JobSummary]:
    names = _names()
    return [JobSummary.of(job, names.get(job.user_id, "?")) for job in get_job_store().list_jobs()]
