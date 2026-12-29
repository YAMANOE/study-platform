"""scripts/grant_plan.py: the administrative grant from the command line."""

from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

import scripts.grant_plan as script
from scripts.grant_plan import grant_plan
from scripts.seed_errors import SeedError
from src.modules.s04_entitlements.catalogue import Plan
from src.modules.s04_entitlements.ledger import LEDGER
from tests.integration.entitlements.helpers import consented, events
from tests.integration.skeleton.test_students import register, sign_in

STUDENT = "ahmad_11"
MINE = "/api/v1/entitlements/me"

pytestmark = pytest.mark.usefixtures("fresh_login_lockout")


@pytest.fixture(autouse=True)
def through_the_test_database(monkeypatch: pytest.MonkeyPatch, db_session: AsyncSession) -> None:
    sessions = async_sessionmaker(bind=db_session.bind, class_=AsyncSession, expire_on_commit=False)
    monkeypatch.setattr(script, "local_session", sessions)


async def test_it_grants_and_ends_a_plan_as_the_staff_routes_do(
    client: AsyncClient, db_session: AsyncSession, test_superuser: dict[str, Any]
):
    student_id = (await register(client)).json()["id"]
    await sign_in(client)
    by = test_superuser["username"]

    said = await grant_plan(STUDENT, Plan.PLUS, by=by)
    assert said.startswith(f"{STUDENT} has Plus until ") and "no consent" in said
    assert (await client.get(MINE)).json()["current"]["plan"] == "plus"

    with pytest.raises(SeedError, match="overlaps"):
        await grant_plan(STUDENT, Plan.PRO, by=by)
    await grant_plan(STUDENT, None, by=by)
    assert (await client.get(MINE)).json()["current"] is None
    with pytest.raises(SeedError, match="has no plan now"):
        await grant_plan(STUDENT, None, by=by)

    await consented(db_session, student_id)
    assert "consent" not in await grant_plan(STUDENT, Plan.PRO, by=by)
    recorded = [kind for kind, _, _ in await events(db_session, LEDGER)]
    assert recorded == ["EntitlementActivated", "EntitlementRevoked", "EntitlementActivated"]


async def test_it_needs_a_student_and_an_account_with_the_permission(
    client: AsyncClient, test_user: dict[str, Any], test_superuser: dict[str, Any]
):
    await register(client)

    for username, by, why in [
        (STUDENT, "nobody", "No account"),
        (STUDENT, test_user["username"], "does not hold entitlement.grant"),
        ("nobody", test_superuser["username"], "No student"),
    ]:
        with pytest.raises(SeedError, match=why):
            await grant_plan(username, Plan.BASIC, by=by)
