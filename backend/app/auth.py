"""Signing up, in and out over HTTP, and the checks other endpoints use to
know who is asking."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, Response

from . import accounts, practice
from .accounts import SESSION_COOKIE, AccountError, TooManyAttempts
from .config import get_settings
from .models import LoginRequest, PasswordChange, SignupRequest, User

router = APIRouter(prefix="/api/auth")


def current_user(request: Request) -> User:
    """The signed-in person making a request; 401 if nobody is signed in."""
    user = accounts.user_for_session(request.cookies.get(SESSION_COOKIE))
    if user is None:
        raise HTTPException(status_code=401, detail="Please sign in.")
    return user


def admin_user(user: User = Depends(current_user)) -> User:
    if not user.is_admin:
        raise HTTPException(status_code=403, detail="This is for the choir's administrators.")
    return user


def _sign_in(response: Response, user: User) -> User:
    settings = get_settings()
    response.set_cookie(
        SESSION_COOKIE,
        accounts.start_session(user.id),
        max_age=settings.session_days * 86400,
        httponly=True,   # the page's scripts cannot read it
        samesite="lax",  # not sent with a request another site makes
        secure=settings.cookie_secure,
        path="/",
    )
    return user


@router.post("/signup", response_model=User)
def signup(body: SignupRequest, response: Response) -> User:
    try:
        user = accounts.create_user(body.name, body.phone, body.password, body.code)
    except AccountError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from None
    return _sign_in(response, user)


@router.post("/login", response_model=User)
def login(body: LoginRequest, response: Response) -> User:
    try:
        user = accounts.authenticate(body.phone, body.password)
    except TooManyAttempts as exc:
        raise HTTPException(status_code=429, detail=str(exc)) from None
    except AccountError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from None
    return _sign_in(response, user)


@router.post("/logout")
def logout(request: Request, response: Response) -> dict:
    token = request.cookies.get(SESSION_COOKIE)
    if token:
        accounts.end_session(token)
    response.delete_cookie(SESSION_COOKIE, path="/")
    return {"status": "ok"}


@router.get("/me")
def me(user: User = Depends(current_user)) -> dict:
    """Who is signed in, and how much they have practised."""
    return {"user": user, "practice": practice.totals(user.id)}


@router.post("/password")
def change_password(
    body: PasswordChange, request: Request, user: User = Depends(current_user)
) -> dict:
    try:
        accounts.change_password(
            user.id, body.current, body.new, keep_token=request.cookies.get(SESSION_COOKIE)
        )
    except AccountError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from None
    return {"status": "ok"}
