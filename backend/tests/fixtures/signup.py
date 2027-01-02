"""Signing up over HTTP, the way the screens do it."""

import zlib
from typing import Any
from uuid import UUID, uuid4

from httpx import AsyncClient, Response

from src.infrastructure.handover import drain
from src.modules.s01_identity.contact.addresses import jordanian_mobile
from src.modules.s01_identity.contact.senders import last_development_code
from tests.fixtures.accounts import reset_signup_budgets

SIGNUPS = "/api/v1/signups"
PASSWORD = "Passw0rd!x"


def phone_of(username: str) -> str:
    """A number of the username's own, so that accounts share one only where a test says so."""
    return f"+96279{zlib.crc32(username.encode()) % 10**7:07d}"


async def ask(client: AsyncClient, path: str, body: dict[str, Any], operation: UUID | str | None = None) -> Response:
    return await client.post(f"{SIGNUPS}{path}", json=body, headers={"Idempotency-Key": str(operation or uuid4())})


def first_step(username: str = "ahmad_11", **more: Any) -> dict[str, Any]:
    return {
        "username": username,
        "password": PASSWORD,
        "family_phone": phone_of(username),
        "email": f"{username}@example.com",
        **more,
    }


async def start(client: AsyncClient, username: str = "ahmad_11", operation: UUID | str | None = None, **more: Any) -> Response:
    return await ask(client, "/", first_step(username, **more), operation)


async def code_sent_to(destination: str) -> str:
    """The newest code the development sender wrote for a number or an address."""
    await drain()
    code = await last_development_code(destination)
    assert code is not None, "nothing was sent there"

    return code


async def confirmed(client: AsyncClient, username: str = "ahmad_11", **more: Any) -> tuple[str, Response]:
    """Steps 1 and 2. The token, and the last answer."""
    asked = first_step(username, **more)
    started = await ask(client, "/", asked)
    if started.status_code != 201:
        return "", started
    token = started.json()["signup_token"]
    by_email = asked.get("channel") == "email"
    code = await code_sent_to(asked["email"].lower() if by_email else jordanian_mobile(asked["family_phone"]))

    return token, await ask(client, "/confirm", {"signup_token": token, "code": code})


async def register(
    client: AsyncClient, username: str = "ahmad_11", operation: UUID | str | None = None, **more: Any
) -> Response:
    """The whole sign-up. Answers the last step's answer, or that of the step that was refused."""
    last = {"name": "أحمد", "grade": 11, "adult": False}
    last |= {name: more.pop(name) for name in ("name", "grade", "adult", "track") if name in more}
    if last["grade"] == 12:
        last.setdefault("track", "stem")
    await reset_signup_budgets()
    token, answer = await confirmed(client, username, **more)
    if answer.status_code != 200:
        return answer

    return await ask(client, "/finish", {"signup_token": token, **last}, operation)
