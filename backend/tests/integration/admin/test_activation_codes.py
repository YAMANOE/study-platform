"""Activation codes: one for a transfer, good once, for one account (D247), and what they open (D196, D207)."""

import asyncio
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import uuid4

import pytest
from httpx import AsyncClient
from sqlalchemy import select, text, update
from sqlalchemy.ext.asyncio import AsyncSession

from src.modules.s03_finance.ledger import LEDGER
from src.modules.s03_finance.models import ActivationCode
from src.modules.s04_entitlements.catalogue import Plan
from src.modules.s04_entitlements.models import Entitlement
from src.modules.s04_entitlements.service import months_after
from tests.integration.entitlements.helpers import consented, events, hold, said, send
from tests.integration.rbac.test_user_permissions import _grant, _login
from tests.integration.skeleton.test_students import register, sign_in

CODES = "/api/v1/activation-codes"
USE = f"{CODES}/use"
ASKED = {"username": "ahmad_11", "plan": "plus", "transfer_ref": "CQ-58120347"}

pytestmark = pytest.mark.usefixtures("fresh_login_lockout")


@pytest.fixture
async def owner(client: AsyncClient, db_session: AsyncSession, test_superuser: dict[str, Any]) -> str:
    """A student who consented exists, and an owner is signed in. Answers the CSRF token."""
    await consented(db_session, (await register(client)).json()["id"])

    return await _login(client, test_superuser)


async def issued(client: AsyncClient, csrf: str, **more: Any) -> dict[str, Any]:
    answer = await send(client, CODES, {**ASKED, **more}, csrf)
    assert answer.status_code == 201, answer.text

    return answer.json()


async def test_an_owner_issues_a_code_and_its_student_opens_the_plan_once(
    client: AsyncClient, db_session: AsyncSession, owner: str
):
    code = await issued(client, owner)
    assert code["state"] == "unused" and code["username"] == "ahmad_11" and code["code"].endswith(code["tail"])
    assert len(code["code"].replace("-", "")) == 16

    csrf, operation = await sign_in(client), uuid4()
    typed = {"code": f" {code['code'].lower().replace('-', ' ')} "}
    opened = await send(client, USE, typed, csrf, operation)
    assert opened.status_code == 201 and opened.json()["plan"] == "plus"
    starts, ends = (datetime.fromisoformat(opened.json()[name]) for name in ("starts_at", "ends_at"))
    assert ends == months_after(starts, 1)
    assert (await client.get("/api/v1/entitlements/me")).json()["current"]["source"] == "activation_code"

    again = await send(client, USE, typed, csrf, operation)
    assert again.json() == opened.json() and again.headers["Idempotency-Replayed"] == "true"
    assert said(await send(client, USE, typed, csrf)) == (409, "activation_code_used")
    assert len(list(await db_session.scalars(select(Entitlement)))) == 1
    assert [kind for kind, _, _ in await events(db_session, LEDGER)] == ["ActivationCodeIssued", "ActivationCodeUsed"]


async def test_the_whole_code_is_stored_nowhere(client: AsyncClient, db_session: AsyncSession, owner: str):
    operation = uuid4()
    first = await send(client, CODES, ASKED, owner, operation)
    code = first.json()["code"]
    assert (await send(client, CODES, ASKED, owner, operation)).json()["code"] == code

    for table in ("activation_code", "operation", "outbox_event"):
        rows = await db_session.execute(text(f"SELECT row_to_json(t)::text FROM s03_finance.{table} t"))
        kept = " ".join(row for (row,) in rows)
        assert kept and code not in kept and code.replace("-", "") not in kept
    listed = (await client.get(CODES)).json()["codes"]
    assert len(listed) == 1 and "code" not in listed[0]


async def test_a_transfer_has_one_code_until_it_is_revoked(client: AsyncClient, owner: str):
    first = await issued(client, owner)
    taken = await send(client, CODES, {**ASKED, "transfer_ref": " cq-58120347 "}, owner)
    assert said(taken) == (409, "transfer_used") and taken.json()["code_id"] == first["id"]
    assert said(await send(client, CODES, {**ASKED, "username": "nobody", "transfer_ref": "X"}, owner)) == (
        404,
        "student_not_found",
    )

    url = f"{CODES}/{first['id']}/revoke"
    assert (await send(client, url, {"reason": " "}, owner)).status_code == 422
    revoked = await send(client, url, {"reason": "التحويل أُعيد"}, owner)
    assert revoked.json()["state"] == "revoked" and revoked.json()["revoke_reason"] == "التحويل أُعيد"
    assert said(await send(client, url, {"reason": "again"}, owner)) == (409, "activation_code_over")
    assert said(await send(client, f"{CODES}/{uuid4()}/revoke", {"reason": "x"}, owner)) == (404, "activation_code_not_found")

    second = await issued(client, owner)
    assert second["code"] != first["code"]
    csrf = await sign_in(client)
    assert said(await send(client, USE, {"code": first["code"]}, csrf)) == (404, "activation_code_wrong")
    assert (await send(client, USE, {"code": second["code"]}, csrf)).status_code == 201


async def test_a_code_says_nothing_to_another_account_and_ends_on_time(
    client: AsyncClient, db_session: AsyncSession, owner: str
):
    code = (await issued(client, owner))["code"]
    await consented(db_session, (await register(client, "omar_11")).json()["id"])
    other = await sign_in(client, "omar_11")
    wrong = await send(client, USE, {"code": code}, other)
    assert (
        said(wrong) == said(await send(client, USE, {"code": "0000-0000-0000-0000"}, other)) == (404, "activation_code_wrong")
    )
    assert wrong.json()["message"] == "هذا الرمز غير صحيح."

    await db_session.execute(update(ActivationCode).values(expires_at=datetime.now(UTC) - timedelta(seconds=1)))
    await db_session.commit()
    assert said(await send(client, USE, {"code": code}, await sign_in(client))) == (409, "activation_code_expired")
    assert await db_session.scalar(select(Entitlement.id)) is None


async def test_without_consent_the_month_does_not_start_and_the_code_is_kept(
    client: AsyncClient, db_session: AsyncSession, owner: str
):
    """Before consent a plan opens only the trial lesson, so its days would be lost (D246)."""
    omar = (await register(client, "omar_11")).json()["id"]
    code = (await issued(client, owner, username="omar_11"))["code"]
    csrf = await sign_in(client, "omar_11")
    early = await send(client, USE, {"code": code}, csrf)
    assert said(early) == (403, "consent_required") and "رمزك محفوظ" in early.json()["message"]
    assert await db_session.scalar(select(Entitlement.id)) is None

    await consented(db_session, omar)
    assert (await send(client, USE, {"code": code}, csrf)).status_code == 201


async def test_it_follows_the_plan_the_student_has(client: AsyncClient, db_session: AsyncSession, owner: str):
    code = await issued(client, owner, months=2)
    held = await hold(db_session, code["student_id"], Plan.BASIC, ends=10)

    opened = (await send(client, USE, {"code": code["code"]}, await sign_in(client))).json()
    assert datetime.fromisoformat(opened["starts_at"]) == held.ends_at
    assert datetime.fromisoformat(opened["ends_at"]) == months_after(held.ends_at, 2)
    mine = (await client.get("/api/v1/entitlements/me")).json()
    assert (mine["current"]["plan"], mine["next"]["plan"]) == ("basic", "plus")


async def test_two_uses_at_once_open_one_period(
    client: AsyncClient, a_session_per_request: AsyncClient, db_session: AsyncSession, owner: str
):
    code = (await issued(client, owner))["code"]
    csrf = await sign_in(a_session_per_request)
    answers = await asyncio.gather(*(send(a_session_per_request, USE, {"code": code}, csrf) for _ in range(5)))
    assert sorted(answer.status_code for answer in answers) == [201, 409, 409, 409, 409]
    assert len(list(await db_session.scalars(select(Entitlement)))) == 1


async def test_the_list_pages_filters_and_finds(client: AsyncClient, owner: str):
    made = [(await issued(client, owner, transfer_ref=f"CQ-{number}"))["id"] for number in range(5)]
    await send(client, f"{CODES}/{made[0]}/revoke", {"reason": "x"}, owner)

    async def page(**query: Any) -> tuple[list[str], str | None]:
        answer = (await client.get(CODES, params=query)).json()
        return [one["id"] for one in answer["codes"]], answer["next_before"]

    first, cursor = await page(limit=2)
    second, cursor = await page(limit=2, before=cursor)
    third, end = await page(limit=2, before=cursor)
    assert first + second + third == made[::-1] and end is None
    assert await page(state="revoked") == ([made[0]], None)
    assert (await page(state="unused"))[0] == made[:0:-1]
    assert await page(search="cq-3") == ([made[3]], None)
    assert len((await page(search="ahmad_11"))[0]) == 5
    assert await page(search="nobody") == ([], None)


@pytest.mark.parametrize("held", [(), ("activation_code.read",), ("activation_code.read", "activation_code.issue")])
async def test_only_a_holder_of_each_permission_passes(
    client: AsyncClient, db_session: AsyncSession, test_user: dict[str, Any], owner: str, held: tuple[str, ...]
):
    code = await issued(client, owner)
    if held:
        await _grant(db_session, test_user["id"], "reader", *held)
    csrf = await _login(client, test_user)
    listed = await client.get(CODES)
    assert listed.status_code == (200 if held else 403)
    if held:
        assert listed.json()["codes"][0]["username"] is None and "ahmad_11" not in listed.text, "a number only (D277)"
        assert (await client.get(CODES, params={"search": "ahmad_11"})).json()["codes"] == []
    assert (await send(client, CODES, ASKED, csrf)).status_code == 403
    assert (await send(client, f"{CODES}/{code['id']}/revoke", {"reason": "x"}, csrf)).status_code == 403
    # Staff are not students: a code opens nothing for them.
    assert (await send(client, USE, {"code": code["code"]}, csrf)).status_code == 404


def test_a_month_ends_on_its_last_day():
    assert months_after(datetime(2027, 1, 31, 16, tzinfo=UTC), 1) == datetime(2027, 2, 28, 16, tzinfo=UTC)
    assert months_after(datetime(2026, 12, 15, tzinfo=UTC), 1) == datetime(2027, 1, 15, tzinfo=UTC)
    assert months_after(datetime(2027, 1, 2, tzinfo=UTC), 12) == datetime(2028, 1, 2, tzinfo=UTC)
