"""The app's database: accounts, sessions, songs and practice time.

One SQLite file in the data directory, which the API and the worker both
mount. SQLite needs no server of its own and is ample for a choir; every
query lives in the module that owns its table, so moving to another database
later means changing those and this file.
"""
from __future__ import annotations

import sqlite3
import threading
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from .config import get_settings

_SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id            INTEGER PRIMARY KEY,
    name          TEXT NOT NULL,
    phone         TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    signup_code   TEXT NOT NULL,
    is_admin      INTEGER NOT NULL DEFAULT 0,
    is_active     INTEGER NOT NULL DEFAULT 1,
    created_at    REAL NOT NULL,
    last_seen_at  REAL
);

CREATE TABLE IF NOT EXISTS sessions (
    token_hash TEXT PRIMARY KEY,
    user_id    INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    created_at REAL NOT NULL,
    expires_at REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS login_failures (
    phone TEXT NOT NULL,
    at    REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS login_failures_by_phone ON login_failures (phone, at);

CREATE TABLE IF NOT EXISTS jobs (
    id         TEXT PRIMARY KEY,
    user_id    INTEGER REFERENCES users(id),
    created_at REAL NOT NULL,
    data       TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS jobs_by_user ON jobs (user_id, created_at);

CREATE TABLE IF NOT EXISTS practice (
    user_id    INTEGER NOT NULL REFERENCES users(id),
    job_id     TEXT NOT NULL REFERENCES jobs(id),
    voice      TEXT NOT NULL,
    sound      TEXT NOT NULL,
    day        TEXT NOT NULL,
    seconds    REAL NOT NULL DEFAULT 0,
    updated_at REAL NOT NULL,
    PRIMARY KEY (user_id, job_id, voice, sound, day)
);
"""

_prepared: set[Path] = set()
_prepare_lock = threading.Lock()


def _open() -> sqlite3.Connection:
    path = get_settings().database_path
    # Transactions are opened and closed by hand below, not by the driver.
    conn = sqlite3.connect(path, timeout=30, isolation_level=None)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    with _prepare_lock:
        if path not in _prepared:
            _prepare(conn)
            _prepared.add(path)
    return conn


def _prepare(conn: sqlite3.Connection) -> None:
    """Set the database file up, the first time this process opens it.

    The API and the worker start together and both arrive here at once on a
    new file. Switching the journal mode does not wait for the other to
    finish the way ordinary statements do, so it is tried again until it can.
    """
    give_up = time.monotonic() + 30
    while True:
        try:
            # Lets the API read while the worker writes, and the other way round.
            conn.execute("PRAGMA journal_mode = WAL")
            conn.executescript(_SCHEMA)
            return
        except sqlite3.OperationalError as exc:
            if "locked" not in str(exc) or time.monotonic() > give_up:
                raise
            time.sleep(0.1)


@contextmanager
def reading() -> Iterator[sqlite3.Connection]:
    """A connection for looking things up."""
    conn = _open()
    try:
        yield conn
    finally:
        conn.close()


@contextmanager
def writing() -> Iterator[sqlite3.Connection]:
    """A connection inside one all-or-nothing change.

    The write lock is taken at the start, so reading a row and writing it
    back cannot interleave with another process doing the same.
    """
    conn = _open()
    try:
        conn.execute("BEGIN IMMEDIATE")
        try:
            yield conn
        except BaseException:
            conn.execute("ROLLBACK")
            raise
        conn.execute("COMMIT")
    finally:
        conn.close()
