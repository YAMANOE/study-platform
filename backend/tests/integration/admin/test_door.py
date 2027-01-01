"""The administration's own sign-in: what each door opens, for how long, and the room for a second step."""

from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.requests import Request

from src.infrastructure.auth import admin_door
from src.infrastructure.auth.admin_door import UNTIL_METADATA, WAITING_COOKIE, account_waiting
from src.infrastructure.auth.setup import auth
from src.infrastructure.config.settings import settings
from src.modules.s16_admin.models import AdminAction
from tests.fixtures.accounts import sign_in_for_real
from tests.integration.rbac.test_user_permissions import _grant
from tests.integration.skeleton.test_students import PASSWORD, register

DOOR = "/api/v1/admin/session"
ME = "/api/v1/admin/me"
CHROME = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"

pytestmark = pytest.mark.usefixtures("fresh_login_lockout")


def typed(user: dict[str, Any]) -> dict[str, str]:
    return {"username": user["username"], "password": user["password"]}


async def test_staff_powers_come_by_this_door_only(
    client: AsyncClient, db_session: AsyncSession, test_user: dict[str, Any], test_superuser: dict[str, Any]
):
    await _grant(db_session, test_user["id"], "reader", "user.read", "student.identity")
    for user in (test_user, test_superuser):
        assert (await client.post("/api/v1/auth/login", data=typed(user))).status_code == 200
        assert (await client.get(ME)).status_code == 403
        assert (await client.get("/api/v1/users/")).status_code == 403
        assert (await client.get("/api/v1/permissions/me")).json() == {"permissions": []}

        await sign_in_for_real(client, user)
        assert (await client.get(ME)).status_code == 200
        assert (await client.get("/api/v1/users/")).status_code == 200


async def test_a_student_is_turned_away_and_signed_in_nowhere(client: AsyncClient):
    await register(client)
    client.cookies.clear()
    right = await client.post(DOOR, data={"username": "ahmad_11", "password": PASSWORD})
    assert (right.status_code, right.json()["code"]) == (403, "not_staff")
    assert "session_id" not in client.cookies
    wrong = await client.post(DOOR, data={"username": "ahmad_11", "password": "nope nope"})
    assert wrong.status_code == 401 and "not_staff" not in wrong.text


async def test_a_session_of_the_administration_ends_on_time(client: AsyncClient, test_superuser: dict[str, Any]):
    opened = (await client.post(DOOR, data=typed(test_superuser))).json()
    ends_in = datetime.fromisoformat(opened["ends_at"]) - datetime.now(UTC)
    assert ends_in <= timedelta(minutes=settings.ADMIN_SESSION_MINUTES)

    def over(session: Any) -> None:
        session.metadata[UNTIL_METADATA] = (datetime.now(UTC) - timedelta(seconds=1)).isoformat()

    await auth.sessions.modify_session(client.cookies["session_id"], over)
    assert (await client.get(ME)).status_code == 403


async def test_while_the_second_step_waits_nothing_is_open(
    client: AsyncClient, test_superuser: dict[str, Any], monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.setattr(settings, "ADMIN_SECOND_STEP", True)
    answer = await client.post(DOOR, data=typed(test_superuser))
    assert answer.json() == {"second_step": True, "csrf_token": None, "ends_at": None}
    assert "session_id" not in client.cookies
    assert (await client.get(ME)).status_code == (await client.get("/api/v1/users/")).status_code == 401

    def waiting(note: str) -> int | None:
        return account_waiting(Request({"type": "http", "headers": [(b"cookie", f"{WAITING_COOKIE}={note}".encode())]}))

    note = client.cookies[WAITING_COOKIE].strip('"')
    assert waiting(note) == test_superuser["id"]
    account, until, signed = note.split(":")
    for forged in (f"{int(account) + 1}:{until}:{signed}", f"{account}:{int(until) + 60}:{signed}", "", "a:b", "1:2:é"):
        assert waiting(forged) is None
    monkeypatch.setattr(admin_door, "WAITING_SECONDS", -1)
    await client.post(DOOR, data=typed(test_superuser))
    assert client.cookies.get(WAITING_COOKIE) in (None, note, f'"{note}"')


async def test_the_record_says_from_which_device(client: AsyncClient, db_session: AsyncSession, test_superuser: dict[str, Any]):
    client.headers["User-Agent"] = CHROME
    await client.post(DOOR, data=typed(test_superuser))
    await client.post(DOOR, data=typed(test_superuser))
    rows = list(await db_session.scalars(select(AdminAction)))
    assert [row.action for row in rows] == ["admin.sign_in"] * 2
    assert rows[0].device is not None and "Chrome" in rows[0].device
    assert rows[0].browser_key == rows[1].browser_key and len(rows[0].browser_key or "") == 64
    assert (await client.get("/api/v1/admin/actions")).json()["actions"][0]["device"] == rows[0].device
