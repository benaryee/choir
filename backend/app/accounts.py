"""Accounts: who may sign up, how a password is kept, and who is signed in.

A person is known by their phone number. A password is never stored, only a
slow salted hash of it; a session is a long random token in the browser's
cookie, of which only a hash is stored here, so neither can be read back out
of the database.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import re
import secrets
import sqlite3
import time

from . import db
from .config import get_settings
from .models import User

SESSION_COOKIE = "choir_session"

_MIN_PASSWORD = 8
_MAX_PASSWORD = 200
# scrypt's work factors: about a tenth of a second and 16 MB per guess.
_SCRYPT = {"n": 2**14, "r": 8, "p": 1}
# A phone number gets this many wrong passwords...
_MAX_FAILURES = 5
# ...in any stretch this long; after that, sign-in is refused until one of
# them is older than this.
_LOCKOUT_SECONDS = 15 * 60


class AccountError(ValueError):
    """Something about a signup or sign-in the person can put right.

    The message is shown to them.
    """


class TooManyAttempts(AccountError):
    pass


def normalise_phone(raw: str) -> str:
    """A phone number in one standard form: ``+`` then the digits with the
    country code, so 024 412 3456 and +233 24 412 3456 are one account."""
    text = (raw or "").strip()
    digits = re.sub(r"\D", "", text)
    if text.startswith("+"):
        pass
    elif digits.startswith("00"):
        digits = digits[2:]
    elif digits.startswith("0"):
        digits = get_settings().default_country_code + digits[1:]
    elif not digits.startswith(get_settings().default_country_code):
        digits = get_settings().default_country_code + digits
    if not 9 <= len(digits) <= 15:
        raise AccountError("That does not look like a phone number.")
    return "+" + digits


def _check_password(password: str) -> None:
    if len(password) < _MIN_PASSWORD:
        raise AccountError(f"Choose a password of at least {_MIN_PASSWORD} characters.")
    if len(password) > _MAX_PASSWORD:
        raise AccountError("That password is too long.")


def _b64(raw: bytes) -> str:
    return base64.b64encode(raw).decode("ascii")


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode("utf-8"), salt=salt, dklen=32, **_SCRYPT)
    return f"scrypt${_SCRYPT['n']}${_SCRYPT['r']}${_SCRYPT['p']}${_b64(salt)}${_b64(digest)}"


def verify_password(password: str, stored: str) -> bool:
    try:
        scheme, n, r, p, salt, digest = stored.split("$")
        if scheme != "scrypt":
            return False
        expected = base64.b64decode(digest)
        actual = hashlib.scrypt(
            password.encode("utf-8"), salt=base64.b64decode(salt),
            n=int(n), r=int(r), p=int(p), dklen=len(expected),
        )
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(actual, expected)


# Checked against when the phone number is unknown, so that a wrong number
# and a wrong password take the same time to refuse.
_NOBODY = hash_password(secrets.token_urlsafe(16))


def user_from_row(row: sqlite3.Row) -> User:
    return User(
        id=row["id"],
        name=row["name"],
        phone=row["phone"],
        is_admin=bool(row["is_admin"]),
        is_active=bool(row["is_active"]),
        signup_code=row["signup_code"],
        created_at=row["created_at"],
        last_seen_at=row["last_seen_at"],
    )


def signup_codes() -> set[str]:
    return {code.strip().upper() for code in get_settings().signup_codes.split(",") if code.strip()}


def create_user(name: str, phone: str, password: str, code: str) -> User:
    """Open an account for someone who holds a valid signup code."""
    name = " ".join((name or "").split())
    if not 2 <= len(name) <= 80:
        raise AccountError("Please enter your name.")
    code = (code or "").strip().upper()
    if code not in signup_codes():
        raise AccountError("That referral code is not valid. Ask your choir director for it.")
    phone = normalise_phone(phone)
    _check_password(password)
    try:
        with db.writing() as conn:
            cursor = conn.execute(
                "INSERT INTO users (name, phone, password_hash, signup_code, created_at)"
                " VALUES (?, ?, ?, ?, ?)",
                (name, phone, hash_password(password), code, time.time()),
            )
            row = conn.execute("SELECT * FROM users WHERE id = ?", (cursor.lastrowid,)).fetchone()
    except sqlite3.IntegrityError:
        raise AccountError("That phone number already has an account. Sign in instead.") from None
    return user_from_row(row)


def authenticate(phone: str, password: str) -> User:
    """The account a phone number and password belong to.

    Says the same thing whether the number or the password was wrong, and
    stops answering for a number that keeps getting it wrong.
    """
    refusal = AccountError("Wrong phone number or password.")
    try:
        phone = normalise_phone(phone)
    except AccountError:
        raise refusal from None

    now = time.time()
    with db.reading() as conn:
        failures = conn.execute(
            "SELECT COUNT(*), MIN(at) FROM login_failures WHERE phone = ? AND at > ?",
            (phone, now - _LOCKOUT_SECONDS),
        ).fetchone()
        row = conn.execute("SELECT * FROM users WHERE phone = ?", (phone,)).fetchone()
    if failures[0] >= _MAX_FAILURES:
        minutes = max(1, round((failures[1] + _LOCKOUT_SECONDS - now) / 60))
        raise TooManyAttempts(
            f"Too many wrong passwords. Try again in {minutes} minute{'' if minutes == 1 else 's'}."
        )

    correct = verify_password(password, row["password_hash"] if row else _NOBODY)
    with db.writing() as conn:
        conn.execute("DELETE FROM login_failures WHERE at <= ?", (now - _LOCKOUT_SECONDS,))
        if row is None or not correct:
            conn.execute("INSERT INTO login_failures (phone, at) VALUES (?, ?)", (phone, now))
        else:
            conn.execute("DELETE FROM login_failures WHERE phone = ?", (phone,))
    if row is None or not correct:
        raise refusal
    if not row["is_active"]:
        raise AccountError("This account has been turned off. Ask your choir director.")
    return user_from_row(row)


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def start_session(user_id: int) -> str:
    """Sign a person in; returns the token to put in their browser's cookie."""
    token = secrets.token_urlsafe(32)
    now = time.time()
    with db.writing() as conn:
        conn.execute("DELETE FROM sessions WHERE expires_at <= ?", (now,))
        conn.execute(
            "INSERT INTO sessions (token_hash, user_id, created_at, expires_at) VALUES (?, ?, ?, ?)",
            (_token_hash(token), user_id, now, now + get_settings().session_days * 86400),
        )
        conn.execute("UPDATE users SET last_seen_at = ? WHERE id = ?", (now, user_id))
    return token


def end_session(token: str) -> None:
    with db.writing() as conn:
        conn.execute("DELETE FROM sessions WHERE token_hash = ?", (_token_hash(token),))


def user_for_session(token: str | None) -> User | None:
    """Who a session cookie belongs to, if it is still good."""
    if not token:
        return None
    now = time.time()
    with db.reading() as conn:
        row = conn.execute(
            "SELECT users.* FROM sessions JOIN users ON users.id = sessions.user_id"
            " WHERE sessions.token_hash = ? AND sessions.expires_at > ? AND users.is_active = 1",
            (_token_hash(token), now),
        ).fetchone()
    if row is None:
        return None
    # "Last seen" only needs to be right to within a few minutes.
    if now - (row["last_seen_at"] or 0) > 300:
        with db.writing() as conn:
            conn.execute("UPDATE users SET last_seen_at = ? WHERE id = ?", (now, row["id"]))
    return user_from_row(row)


def get_user(user_id: int) -> User | None:
    with db.reading() as conn:
        row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    return user_from_row(row) if row else None


def find_user(phone: str) -> User | None:
    with db.reading() as conn:
        row = conn.execute("SELECT * FROM users WHERE phone = ?", (normalise_phone(phone),)).fetchone()
    return user_from_row(row) if row else None


def change_password(user_id: int, current: str, new: str, keep_token: str | None = None) -> None:
    """Change one's own password. Every other device is signed out."""
    with db.reading() as conn:
        row = conn.execute("SELECT password_hash FROM users WHERE id = ?", (user_id,)).fetchone()
    if row is None or not verify_password(current, row["password_hash"]):
        raise AccountError("Your current password is not right.")
    _check_password(new)
    _set_password(user_id, new, keep_token)


def reset_password(user_id: int) -> str:
    """Give an account a new password picked here, and sign it out everywhere.

    Returns the password, for whoever asked to pass on; it is not kept.
    """
    # Unambiguous to read out or type from a message: no 0/O or 1/l/I.
    alphabet = "abcdefghjkmnpqrstuvwxyz23456789"
    password = "".join(secrets.choice(alphabet) for _ in range(10))
    _set_password(user_id, password, keep_token=None)
    return password


def _set_password(user_id: int, password: str, keep_token: str | None) -> None:
    with db.writing() as conn:
        conn.execute(
            "UPDATE users SET password_hash = ? WHERE id = ?", (hash_password(password), user_id)
        )
        conn.execute(
            "DELETE FROM sessions WHERE user_id = ? AND token_hash != ?",
            (user_id, _token_hash(keep_token) if keep_token else ""),
        )


def set_active(user_id: int, active: bool) -> None:
    """Turn an account off (it can no longer sign in) or back on."""
    with db.writing() as conn:
        conn.execute("UPDATE users SET is_active = ? WHERE id = ?", (int(active), user_id))
        if not active:
            conn.execute("DELETE FROM sessions WHERE user_id = ?", (user_id,))


def set_admin(user_id: int, admin: bool) -> None:
    with db.writing() as conn:
        conn.execute("UPDATE users SET is_admin = ? WHERE id = ?", (int(admin), user_id))
