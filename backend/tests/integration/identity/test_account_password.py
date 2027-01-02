"""A student types the password again to change or close the account, as for a device or a session (D159, D160)."""

from typing import Any
from uuid import UUID

import pytest
from httpx import AsyncClient, Response
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.modules.s01_identity.ledger import LEDGER
from src.modules.s01_identity.user.models import User
from tests.integration.entitlements.helpers import events, said
from tests.integration.identity.helpers import ME, Browser, signed_in
from tests.integration.skeleton.test_students import PASSWORD, register

ACCOUNT = "/api/v1/users/ahmad_11"
RENAME = {"username": "ahmad_12"}

pytestmark = pytest.mark.usefixtures("fresh_login_lockout")


@pytest.fixture
async def tablet(client: AsyncClient) -> Browser:
    await register(client)

    return await signed_in(client)


async def change(tablet: Browser, method: str, password: Any = None, operation: UUID | None = None) -> Response:
    body = {**(RENAME if method == "PATCH" else {}), **({"password": password} if password is not None else {})}

    return await tablet.send(method, ACCOUNT, operation, **({"json": body} if body else {}))


async def untouched(db: AsyncSession) -> bool:
    found = select(func.count()).select_from(User).where(User.username == "ahmad_11", User.is_deleted.is_(False))

    return await db.scalar(found) == 1


@pytest.mark.parametrize("method", ["PATCH", "DELETE"])
async def test_an_open_account_is_not_enough(tablet: Browser, db_session: AsyncSession, method: str):
    assert said(await change(tablet, method)) == (403, "password_required")
    assert said(await change(tablet, method, "not it")) == (403, "password_incorrect")
    assert (await change(tablet, method, "")).status_code == 422

    assert await untouched(db_session)
    assert (await tablet.get(ME)).json()["username"] == "ahmad_11"
    assert await events(db_session, LEDGER, "AccountChanged", "AccountClosed") == []


async def test_the_right_password_changes_the_account_once(tablet: Browser, db_session: AsyncSession):
    operation = UUID(int=7)

    first = await change(tablet, "PATCH", PASSWORD, operation)

    assert (first.status_code, first.json()) == (200, {"message": "User updated successfully"})
    assert (await tablet.get(ME)).json()["username"] == "ahmad_12"
    assert [kind for kind, _, _ in await events(db_session, LEDGER, "AccountChanged")] == ["AccountChanged"]
    again = await tablet.send("PATCH", "/api/v1/users/ahmad_12", operation, json={**RENAME, "password": PASSWORD})
    assert (again.status_code, again.headers["Idempotency-Replayed"]) == (200, "true")
    assert len(await events(db_session, LEDGER, "AccountChanged")) == 1


async def test_the_right_password_closes_the_account(tablet: Browser, db_session: AsyncSession, client: AsyncClient):
    assert (await change(tablet, "DELETE", PASSWORD)).status_code == 200

    assert (await tablet.get(ME)).status_code == 401
    assert (await Browser(client).sign_in()).status_code == 401
    assert [kind for kind, _, _ in await events(db_session, LEDGER, "AccountClosed")] == ["AccountClosed"]


@pytest.mark.parametrize("method", ["PATCH", "DELETE"])
async def test_guessing_is_stopped_by_the_same_budget(tablet: Browser, db_session: AsyncSession, method: str):
    answers = [await change(tablet, method, f"guess {turn}") for turn in range(6)]

    assert [one.status_code for one in answers] == [403] * 5 + [429]
    assert (await change(tablet, method, PASSWORD)).status_code == 429
    assert await untouched(db_session)


@pytest.mark.parametrize("method", ["PATCH", "DELETE"])
async def test_a_student_sends_an_operation_id(tablet: Browser, client: AsyncClient, db_session: AsyncSession, method: str):
    client.cookies.clear()
    headers = {"X-CSRF-Token": tablet.csrf, "Cookie": "; ".join(f"{name}={value}" for name, value in tablet.cookies.items())}

    answer = await client.request(method, ACCOUNT, json={"password": PASSWORD}, headers=headers)

    assert said(answer) == (400, "operation_id_required")
    assert await untouched(db_session)


async def test_a_taken_username_leaves_the_account_as_it_was(tablet: Browser, client: AsyncClient, db_session: AsyncSession):
    await register(client, "ahmad_12")

    assert (await change(tablet, "PATCH", PASSWORD)).status_code == 409
    assert await untouched(db_session)
    assert await events(db_session, LEDGER, "AccountChanged") == []
