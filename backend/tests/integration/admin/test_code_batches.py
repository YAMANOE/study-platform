"""Batches of codes for paper: whole once, worth nothing before they are activated, and stopped in one step."""

import asyncio
from typing import Any
from uuid import uuid4

import pytest
from httpx import AsyncClient
from sqlalchemy import event, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from src.infrastructure.config.settings import settings
from src.modules.s04_entitlements.models import Entitlement
from src.modules.s16_admin.models import AdminAction
from tests.integration.entitlements.helpers import consented, said, send
from tests.integration.rbac.test_user_permissions import _grant, _login
from tests.integration.skeleton.test_students import register, sign_in

CODES = "/api/v1/activation-codes"
BATCHES = f"{CODES}/batches"
USE = f"{CODES}/use"
ASKED = {"label": "مكتبة الجامعة، شباط", "reason": "طلب المكتبة", "plan": "plus", "size": 3}

pytestmark = pytest.mark.usefixtures("fresh_login_lockout")


@pytest.fixture
async def owner(client: AsyncClient, db_session: AsyncSession, test_superuser: dict[str, Any]) -> str:
    """Two students who consented, and an owner signed in. Answers the CSRF token."""
    for name in ("ahmad_11", "omar_11"):
        await consented(db_session, (await register(client, name)).json()["id"])

    return await _login(client, test_superuser)


async def made(client: AsyncClient, csrf: str, *, activated: bool = True, **more: Any) -> dict[str, Any]:
    answer = await send(client, BATCHES, {**ASKED, **more}, csrf)
    assert answer.status_code == 201, answer.text
    batch: dict[str, Any] = answer.json()
    if activated:
        assert (await send(client, f"{BATCHES}/{batch['id']}/activate", {}, csrf)).status_code == 200

    return batch


async def test_two_hundred_codes_come_at_once_all_different(client: AsyncClient, db_session: AsyncSession, owner: str):
    asked: list[str] = []
    event.listen(db_session.bind.sync_engine, "before_cursor_execute", lambda *call: asked.append(call[2]))  # type: ignore[union-attr]
    batch = await made(client, owner, activated=False, size=settings.CODE_BATCH_MAX)
    assert len([one for one in asked if "INSERT INTO s03_finance.activation_code" in one]) == 1, "one statement for them all"

    assert [one["serial"] for one in batch["codes"]] == list(range(1, 201))
    assert len({one["code"] for one in batch["codes"]}) == 200
    assert (await send(client, BATCHES, {**ASKED, "size": settings.CODE_BATCH_MAX + 1}, owner)).status_code == 422
    await made(client, owner, activated=False, size=settings.CODE_BATCH_MAX)
    over = await send(client, BATCHES, {**ASKED, "size": settings.CODE_BATCH_MAX}, owner)
    assert said(over) == (409, "codes_of_the_day_reached") and over.json()["left"] == settings.CODE_BATCH_MAX_A_DAY - 400


async def test_the_codes_are_whole_once_and_stored_nowhere(client: AsyncClient, db_session: AsyncSession, owner: str):
    operation = uuid4()
    first = (await send(client, BATCHES, ASKED, owner, operation)).json()
    again = (await send(client, BATCHES, ASKED, owner, operation)).json()
    assert again == {**first, "codes": None}, "they are drawn at random: nothing can say them again"

    for schema, table in (("s03_finance", name) for name in ("activation_code", "code_batch", "operation", "outbox_event")):
        rows = await db_session.execute(text(f"SELECT row_to_json(t)::text FROM {schema}.{table} t"))
        kept = " ".join(row for (row,) in rows)
        assert kept and not [one for one in first["codes"] if one["code"] in kept or one["code"].replace("-", "") in kept]
    listed = (await client.get(CODES, params={"batch": first["id"]})).json()["codes"]
    assert sorted(one["serial"] for one in listed) == [1, 2, 3] and all(one["student_id"] is None for one in listed)


async def test_whoever_holds_a_code_uses_it_once_after_the_batch_is_activated(
    client: AsyncClient, db_session: AsyncSession, owner: str, test_superuser: dict[str, Any]
):
    batch = await made(client, owner, activated=False)
    first, second = (one["code"] for one in batch["codes"][:2])
    csrf = await sign_in(client)
    assert said(await send(client, USE, {"code": first}, csrf)) == (404, "activation_code_wrong"), "not handed over yet"

    owner = await _login(client, test_superuser)
    assert (await send(client, f"{BATCHES}/{batch['id']}/activate", {}, owner)).json()["activated_at"]
    assert said(await send(client, f"{BATCHES}/{batch['id']}/activate", {}, owner)) == (409, "code_batch_over")

    csrf = await sign_in(client)
    assert (await send(client, USE, {"code": first}, csrf)).json()["plan"] == "plus"
    assert said(await send(client, USE, {"code": first}, csrf)) == (409, "activation_code_used")
    other = await sign_in(client, "omar_11")
    assert said(await send(client, USE, {"code": first}, other)) == (404, "activation_code_wrong")
    assert (await send(client, USE, {"code": second}, other)).status_code == 201
    assert len(list(await db_session.scalars(select(Entitlement)))) == 2


async def test_a_stopped_batch_ends_what_was_not_used(
    client: AsyncClient, db_session: AsyncSession, owner: str, test_superuser: dict[str, Any]
):
    batch = await made(client, owner)
    used, left, _ = (one["code"] for one in batch["codes"])
    student = await sign_in(client)
    assert (await send(client, USE, {"code": used}, student)).status_code == 201

    owner = await _login(client, test_superuser)
    url = f"{BATCHES}/{batch['id']}/stop"
    assert (await send(client, url, {"reason": " "}, owner)).status_code == 422
    stopped = (await send(client, url, {"reason": "ضاعت"}, owner)).json()
    assert (stopped["used"], stopped["revoked"], stopped["stop_reason"]) == (1, 2, "ضاعت")
    assert said(await send(client, url, {"reason": "x"}, owner)) == (409, "code_batch_over")
    assert said(await send(client, f"{BATCHES}/{batch['id']}/activate", {}, owner)) == (409, "code_batch_over")
    assert said(await send(client, f"{BATCHES}/{uuid4()}/stop", {"reason": "x"}, owner)) == (404, "code_batch_not_found")

    other = await sign_in(client, "omar_11")
    assert said(await send(client, USE, {"code": left}, other)) == (404, "activation_code_wrong")
    assert len(list(await db_session.scalars(select(Entitlement)))) == 1, "the plan already opened stays"
    record = await db_session.execute(
        select(AdminAction.detail, AdminAction.reason)
        .where(AdminAction.action == "activation_code.batch")
        .order_by(AdminAction.position)
    )
    assert [tuple(row) for row in record] == [("made 3 plus", "طلب المكتبة"), ("activated", None), ("stopped", "ضاعت")]


async def test_one_code_of_a_batch_can_be_stopped_alone(client: AsyncClient, owner: str):
    batch = await made(client, owner)
    lost = next(one for one in (await client.get(CODES, params={"batch": batch["id"]})).json()["codes"] if one["serial"] == 2)
    assert (await send(client, f"{CODES}/{lost['id']}/revoke", {"reason": "ورقة ضاعت"}, owner)).json()["state"] == "revoked"

    csrf = await sign_in(client)
    answers = [said(await send(client, USE, {"code": batch["codes"][place]["code"]}, csrf))[0] for place in (1, 0)]
    assert answers == [404, 201]


async def test_two_students_with_one_code_open_one_plan(
    client: AsyncClient, a_session_per_request: AsyncClient, db_session: AsyncSession, owner: str
):
    code = (await made(client, owner))["codes"][0]["code"]
    signed_in = []
    for name in ("ahmad_11", "omar_11"):
        a_session_per_request.cookies.clear()  # signing in over a session ends it
        csrf = await sign_in(a_session_per_request, name)
        signed_in.append((csrf, dict(a_session_per_request.cookies)))

    async def use(csrf: str, cookies: dict[str, str]) -> int:
        headers = {
            "X-CSRF-Token": csrf,
            "Idempotency-Key": str(uuid4()),
            "Cookie": "; ".join(f"{name}={value}" for name, value in cookies.items()),
        }
        a_session_per_request.cookies.clear()
        return (await a_session_per_request.post(USE, json={"code": code}, headers=headers)).status_code

    assert sorted(await asyncio.gather(*(use(*one) for one in signed_in))) == [201, 404]
    assert len(list(await db_session.scalars(select(Entitlement)))) == 1


async def test_the_list_counts_and_pages(client: AsyncClient, owner: str):
    made_ids = [(await made(client, owner, label=f"دفعة {number}"))["id"] for number in range(3)]
    first = (await client.get(BATCHES, params={"limit": 2})).json()
    rest = (await client.get(BATCHES, params={"limit": 2, "before": first["next_before"]})).json()
    assert [one["id"] for one in first["batches"] + rest["batches"]] == made_ids[::-1] and rest["next_before"] is None
    assert first["batches"][0]["size"] == 3 and first["batches"][0]["used"] == 0 and "codes" not in first["batches"][0]


async def test_issuing_codes_one_by_one_does_not_allow_batches(
    client: AsyncClient, db_session: AsyncSession, test_user: dict[str, Any], owner: str
):
    batch = await made(client, owner, activated=False)
    await _grant(db_session, test_user["id"], "clerk", "activation_code.read", "activation_code.issue")
    csrf = await _login(client, test_user)
    assert (await client.get(BATCHES)).status_code == 200
    assert (await send(client, BATCHES, ASKED, csrf)).status_code == 403
    for step in ("activate", "stop"):
        assert (await send(client, f"{BATCHES}/{batch['id']}/{step}", {"reason": "x"}, csrf)).status_code == 403
