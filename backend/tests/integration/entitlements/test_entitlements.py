"""Plans over HTTP: what each opens, granting, revoking, and the guard other modules use (docs/api-entitlements.md)."""

import asyncio
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import uuid4

import pytest
from fastapi import APIRouter, FastAPI, Query
from httpx import ASGITransport, AsyncClient, Response
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.infrastructure.database.session import async_session
from src.modules.common.utils.error_handler import register_exception_handlers
from src.modules.s01_identity.role.models import Role, RolePermission, UserRole
from src.modules.s04_entitlements.access import require_feature
from src.modules.s04_entitlements.catalogue import FEATURES, Plan, features_in
from src.modules.s04_entitlements.ledger import LEDGER
from src.modules.s04_entitlements.models import Entitlement
from src.wiring.events import LEDGERS
from tests.integration.entitlements.helpers import consented, events, hold, said, send
from tests.integration.skeleton.test_students import register, sign_in

BASE = "/api/v1/entitlements"
GRANTS = f"{BASE}/grants"

pytestmark = pytest.mark.usefixtures("fresh_login_lockout")


async def staff_sign_in(client: AsyncClient, user: dict[str, Any]) -> str:
    client.cookies.clear()
    answer = await client.post("/api/v1/auth/login", data={"username": user["username"], "password": user["password"]})
    assert answer.status_code == 200, answer.text

    return str(answer.json()["csrf_token"])


def asked(student_id: str, plan: Plan = Plan.PLUS, **more: Any) -> dict[str, Any]:
    ends = datetime.now(UTC) + timedelta(days=30)

    return {"student_id": student_id, "plan": plan.value, "ends_at": ends.isoformat(), "reason": "تجربة", **more}


def days(count: float) -> str:
    return (datetime.now(UTC) + timedelta(days=count)).isoformat()


@pytest.fixture
async def student_id(client: AsyncClient) -> str:
    return str((await register(client)).json()["id"])


@pytest.fixture
async def guarded(db_session: AsyncSession) -> AsyncIterator[AsyncClient]:
    """An app of its own with one route behind each feature, as another module would write it."""
    router = APIRouter()

    async def nothing() -> dict[str, bool]:
        return {"opened": True}

    async def is_trial(lesson: str = Query("")) -> bool:
        return lesson == "trial"

    for key in FEATURES:
        router.add_api_route(f"/{key}", nothing, dependencies=[require_feature(key)])
        router.add_api_route(f"/lesson/{key}", nothing, dependencies=[require_feature(key, trial_lesson=is_trial)])

    other = FastAPI()
    register_exception_handlers(other)
    other.include_router(router)

    async def same_session() -> AsyncIterator[AsyncSession]:
        yield db_session

    other.dependency_overrides[async_session] = same_session
    async with AsyncClient(transport=ASGITransport(app=other), base_url="http://test") as caller:
        yield caller


# --- the test the build plan asks for -----------------------------------------------------------------------------


@pytest.mark.parametrize("plan", [None, *Plan], ids=lambda plan: plan.value if plan else "no_plan")
async def test_each_of_the_61_features_opens_or_stays_locked_by_plan(
    client: AsyncClient, guarded: AsyncClient, db_session: AsyncSession, student_id: str, plan: Plan | None
):
    """33-Build-Plan.md, step 3: through a real session, a real guard and the student's own list."""
    await consented(db_session, student_id)
    if plan is not None:
        await hold(db_session, student_id, plan)
    await sign_in(client)
    guarded.cookies = client.cookies

    listed = {one["key"]: one for one in (await client.get(f"{BASE}/me")).json()["features"]}
    answers = {key: await guarded.get(f"/{key}") for key in FEATURES}

    assert len(answers) == 61
    expected = features_in(plan) if plan else frozenset()
    assert {key for key, answer in answers.items() if answer.status_code == 200} == expected
    assert {key for key, one in listed.items() if one["open"]} == expected
    for key in FEATURES.keys() - expected:
        refused = answers[key].json()
        assert said(answers[key]) == (403, "feature_not_in_plan" if plan else "subscription_required")
        assert (refused["feature"], refused["needed_plan"]) == (key, FEATURES[key].plan.value)
        assert refused["message"]
        assert listed[key]["locked_by"] == refused["code"]


# --- the guard ----------------------------------------------------------------------------------------------------


async def test_without_consent_only_the_trial_lesson_is_open(
    client: AsyncClient, guarded: AsyncClient, db_session: AsyncSession, student_id: str
):
    """D246: even a plan opens nothing before consent, and the trial lesson needs neither."""
    await hold(db_session, student_id, Plan.PRO)
    await sign_in(client)
    guarded.cookies = client.cookies

    async def lesson(key: str, which: str) -> Response:
        return await guarded.get(f"/lesson/{key}", params={"lesson": which})

    assert {said(await guarded.get(f"/{key}")) for key in FEATURES} == {(403, "consent_required")}
    assert (await lesson("book.full_page", "trial")).status_code == 200
    assert said(await lesson("book.full_page", "another")) == (403, "consent_required")
    assert said(await lesson("mathlab.review_steps", "trial")) == (403, "consent_required")
    mine = (await client.get(f"{BASE}/me")).json()
    assert (mine["consented"], mine["current"]["plan"]) == (False, "pro")
    assert {one["locked_by"] for one in mine["features"]} == {"consent_required"}


async def test_the_guard_asks_for_a_student(client: AsyncClient, guarded: AsyncClient, test_superuser: dict[str, Any]):
    assert (await guarded.get("/book.library")).status_code == 401
    await staff_sign_in(client, test_superuser)
    guarded.cookies = client.cookies
    assert said(await guarded.get("/book.library")) == (404, "student_not_found")


@pytest.mark.parametrize(("starts", "ends"), [(-31, -1), (1, 31)])
async def test_a_period_that_ended_or_has_not_begun_opens_nothing(
    client: AsyncClient, guarded: AsyncClient, db_session: AsyncSession, student_id: str, starts: int, ends: int
):
    await consented(db_session, student_id)
    await hold(db_session, student_id, Plan.PRO, starts=starts, ends=ends)
    await sign_in(client)
    guarded.cookies = client.cookies

    assert said(await guarded.get("/book.library")) == (403, "subscription_required")
    mine = (await client.get(f"{BASE}/me")).json()
    assert mine["current"] is None
    assert (mine["next"] is not None) == (starts > 0)


async def test_the_next_period_takes_over_when_the_first_ends(client: AsyncClient, db_session: AsyncSession, student_id: str):
    await hold(db_session, student_id, Plan.PRO, starts=-31, ends=-1)
    await hold(db_session, student_id, Plan.BASIC, starts=-1, ends=30)
    await hold(db_session, student_id, Plan.PLUS, starts=30, ends=60)
    await sign_in(client)

    mine = (await client.get(f"{BASE}/me")).json()

    assert (mine["current"]["plan"], mine["next"]["plan"]) == ("basic", "plus")


# --- the public list ----------------------------------------------------------------------------------------------


async def test_the_plans_are_public_and_have_no_price(client: AsyncClient):
    answer = await client.get(f"{BASE}/plans")

    assert answer.status_code == 200
    body = answer.json()
    assert [(plan["key"], plan["title"], plan["feature_count"]) for plan in body["plans"]] == [
        ("basic", "Basic", 43),
        ("plus", "Plus", 56),
        ("pro", "Pro", 61),
    ]
    assert len(body["features"]) == 61
    assert set(body["plans"][0]) == {"key", "title", "feature_count", "added_count"}
    assert set(body["features"][0]) == {"key", "section", "title", "plans", "fixed_limits"}


# --- granting and revoking ----------------------------------------------------------------------------------------


async def test_grant_read_and_revoke(
    client: AsyncClient, db_session: AsyncSession, student_id: str, test_superuser: dict[str, Any]
):
    csrf = await staff_sign_in(client, test_superuser)

    granted = await send(client, GRANTS, asked(student_id), csrf)
    body = granted.json()
    assert (granted.status_code, body["state"], body["plan"], body["source"]) == (201, "active", "plus", "administrative")
    assert body["granted_by"] == test_superuser["id"]

    revoked = await send(client, f"{GRANTS}/{body['id']}/revoke", {"reason": "انتهت التجربة"}, csrf)
    history = (await client.get(f"{BASE}/students/{student_id}")).json()["entitlements"]

    assert (revoked.status_code, revoked.json()["state"]) == (200, "revoked")
    assert history == [revoked.json()]
    assert (history[0]["reason"], history[0]["revoke_reason"]) == ("تجربة", "انتهت التجربة")
    assert await events(db_session, LEDGER) == [
        ("EntitlementActivated", body["id"], 1),
        ("EntitlementRevoked", body["id"], 2),
    ]
    assert LEDGER in LEDGERS
    assert said(await send(client, f"{GRANTS}/{body['id']}/revoke", {"reason": "x"}, csrf)) == (409, "entitlement_over")


async def test_the_same_grant_twice_activates_once_and_never_again_after_a_revocation(
    client: AsyncClient, db_session: AsyncSession, student_id: str, test_superuser: dict[str, Any]
):
    """The rule payment will rely on, and D207 case 4."""
    csrf = await staff_sign_in(client, test_superuser)
    operation, body = uuid4(), asked(student_id)

    first = await send(client, GRANTS, body, csrf, operation)
    again = await send(client, GRANTS, body, csrf, operation)
    await send(client, f"{GRANTS}/{first.json()['id']}/revoke", {"reason": "refund"}, csrf)
    late = await send(client, GRANTS, body, csrf, operation)

    assert again.json() == late.json() == first.json()
    assert again.headers["Idempotency-Replayed"] == late.headers["Idempotency-Replayed"] == "true"
    history = (await client.get(f"{BASE}/students/{student_id}")).json()["entitlements"]
    assert [one["state"] for one in history] == ["revoked"]
    assert len(await events(db_session, LEDGER, "EntitlementActivated")) == 1
    assert said(await send(client, GRANTS, {**body, "plan": "pro"}, csrf, operation)) == (409, "operation_id_conflict")


@pytest.mark.parametrize("same_operation", [True, False])
async def test_grants_at_the_same_moment_activate_once(
    a_session_per_request: AsyncClient, db_session: AsyncSession, test_superuser: dict[str, Any], same_operation: bool
):
    client = a_session_per_request
    student_id = (await register(client)).json()["id"]
    csrf = await staff_sign_in(client, test_superuser)
    shared, body = uuid4(), asked(student_id)

    answers = await asyncio.gather(*(send(client, GRANTS, body, csrf, shared if same_operation else uuid4()) for _ in range(5)))

    assert sorted(answer.status_code for answer in answers) == ([201] * 5 if same_operation else [201, 409, 409, 409, 409])
    assert await db_session.scalar(select(func.count()).select_from(Entitlement)) == 1


async def test_periods_may_touch_and_not_overlap(client: AsyncClient, student_id: str, test_superuser: dict[str, Any]):
    csrf = await staff_sign_in(client, test_superuser)
    end = days(30)
    first = await send(client, GRANTS, asked(student_id, ends_at=end), csrf)

    inside = await send(client, GRANTS, asked(student_id, Plan.PRO, starts_at=days(29), ends_at=days(60)), csrf)
    after = await send(client, GRANTS, asked(student_id, Plan.PRO, starts_at=end, ends_at=days(60)), csrf)

    assert (*said(inside), inside.json()["entitlement_id"]) == (409, "entitlement_overlap", first.json()["id"])
    assert (after.status_code, after.json()["state"]) == (201, "scheduled")

    # To change the plan now, the old one is revoked first.
    await send(client, f"{GRANTS}/{first.json()['id']}/revoke", {"reason": "upgrade"}, csrf)
    assert (await send(client, GRANTS, asked(student_id, Plan.PRO, ends_at=end), csrf)).status_code == 201


async def test_a_grant_that_cannot_be(client: AsyncClient, student_id: str, test_superuser: dict[str, Any]):
    csrf = await staff_sign_in(client, test_superuser)

    async def tried(**change: Any) -> tuple[int, str | None]:
        return said(await send(client, GRANTS, {**asked(student_id), **change}, csrf))

    assert await tried(ends_at=days(-1)) == (422, "period_in_the_past")
    assert await tried(student_id=str(uuid4())) == (404, "student_not_found")
    assert await tried(starts_at=days(40)) == (422, None)
    assert await tried(plan="gold") == (422, None)
    assert await tried(reason="  ") == (422, None)
    assert await tried(price=5) == (422, None)
    assert await tried(ends_at="2027-01-30T00:00:00") == (422, None)
    assert said(await send(client, f"{GRANTS}/{uuid4()}/revoke", {"reason": "x"}, csrf)) == (404, "entitlement_not_found")
    assert said(await client.get(f"{BASE}/students/{uuid4()}")) == (404, "student_not_found")


async def test_staff_routes_need_their_own_permission(
    client: AsyncClient, db_session: AsyncSession, student_id: str, test_user: dict[str, Any]
):
    held = await hold(db_session, student_id, Plan.BASIC, starts=-9, ends=-1)

    async def tried(csrf: str | None) -> list[int]:
        return [
            (await send(client, GRANTS, asked(student_id), csrf)).status_code,
            (await send(client, f"{GRANTS}/{held.id}/revoke", {"reason": "x"}, csrf)).status_code,
            (await client.get(f"{BASE}/students/{student_id}")).status_code,
        ]

    assert await tried(None) == [401, 401, 401]
    assert await tried(await sign_in(client)) == [403, 403, 403]
    assert await tried(await staff_sign_in(client, test_user)) == [403, 403, 403]

    role = Role(name="grants")
    db_session.add(role)
    await db_session.flush()
    db_session.add_all(
        [
            RolePermission(role_id=role.id, permission_name="entitlement.grant"),
            UserRole(user_id=test_user["id"], role_id=role.id),
        ]
    )
    await db_session.commit()
    assert await tried(await staff_sign_in(client, test_user)) == [201, 403, 403]


async def test_writes_need_the_token_and_the_operation_id(client: AsyncClient, student_id: str, test_superuser: dict[str, Any]):
    csrf = await staff_sign_in(client, test_superuser)

    no_token = await send(client, GRANTS, asked(student_id))
    no_operation = await client.post(GRANTS, json=asked(student_id), headers={"X-CSRF-Token": csrf})

    assert no_token.status_code == 403
    assert said(no_operation) == (400, "operation_id_required")


async def test_my_plan_is_for_a_student(client: AsyncClient, test_superuser: dict[str, Any]):
    assert (await client.get(f"{BASE}/me")).status_code == 401
    await staff_sign_in(client, test_superuser)
    assert said(await client.get(f"{BASE}/me")) == (404, "student_not_found")
