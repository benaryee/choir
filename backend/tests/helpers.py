"""Shared by the tests: fresh browsers, fresh people."""
from __future__ import annotations

import itertools

from fastapi.testclient import TestClient

from app import accounts
from app.main import app

PASSWORD = "a good password"
_numbers = itertools.count(244000000)


def browser() -> TestClient:
    """A client with its own cookies, like one person's browser."""
    return TestClient(app)


def new_phone() -> str:
    return f"0{next(_numbers)}"


def member(name: str = "Ama Mensah", admin: bool = False) -> tuple[TestClient, dict]:
    """A signed-up, signed-in person and their account."""
    client = browser()
    response = client.post(
        "/api/auth/signup",
        json={"name": name, "phone": new_phone(), "password": PASSWORD, "code": "VBCI-DOM"},
    )
    assert response.status_code == 200, response.text
    user = response.json()
    if admin:
        accounts.set_admin(user["id"], True)
    return client, user
