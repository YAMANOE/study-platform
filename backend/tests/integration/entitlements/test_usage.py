"""Counting a service that has a quota: hold, act, confirm or release (D200, D207, D245)."""

import asyncio
from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from src.modules.common.operations import OperationIdConflictError
from src.modules.s04_entitlements import catalogue
from src.modules.s04_entitlements.access import check_feature
from src.modules.s04_entitlements.catalogue import Plan
from src.modules.s04_entitlements.constants import UsageState
from src.modules.s04_entitlements.exceptions import (
    ConsentRequiredError,
    FeatureNotInPlanError,
    QuotaExhaustedError,
    SubscriptionRequiredError,
    UsageSettledError,
)
from src.modules.s04_entitlements.ledger import LEDGER
from src.modules.s04_entitlements.usage import confirm_usage, release_usage, reserve_usage
from tests.integration.entitlements.helpers import consented, events, hold
from tests.integration.skeleton.test_students import register, sign_in

REPLIES = "video.follow_up_question"
REVIEWS = "mathlab.review_steps"
MINUTES = "video.voice_dialogue"

pytestmark = pytest.mark.usefixtures("fresh_login_lockout")


@pytest.fixture
def quota(monkeypatch: pytest.MonkeyPatch) -> None:
    """Ten replies and ten reviews. Made up: no document gives a number."""
    monkeypatch.setattr(catalogue, "PERIOD_QUOTAS", {(Plan.PLUS, REPLIES): 10, (Plan.PLUS, REVIEWS): 10})


@pytest.fixture
async def student(client: AsyncClient, db_session: AsyncSession) -> UUID:
    """A consenting student on Plus."""
    student_id = UUID((await register(client)).json()["id"])
    await consented(db_session, student_id)
    await hold(db_session, student_id, Plan.PLUS)

    return student_id


async def allowance(client: AsyncClient, key: str = REPLIES) -> dict:
    await sign_in(client)
    features = (await client.get("/api/v1/entitlements/me")).json()["features"]

    return next(one["allowance"] for one in features if one["key"] == key)


async def test_a_failed_action_costs_nothing(client: AsyncClient, db_session: AsyncSession, student: UUID, quota: None):
    failed = await reserve_usage(db_session, student, REPLIES, operation_id=uuid4(), amount=4)
    assert (await allowance(client))["remaining"] == 6
    await release_usage(db_session, failed.id)
    assert (await allowance(client))["remaining"] == 10

    worked = await reserve_usage(db_session, student, REPLIES, operation_id=uuid4(), amount=8)
    await confirm_usage(db_session, worked.id)

    assert await allowance(client) == {"unit": "reply", "limit": 10, "used": 8, "remaining": 2, "near_limit": True}
    assert [event for event, _, _ in await events(db_session, LEDGER)] == [
        "UsageReserved",
        "UsageReleased",
        "UsageReserved",
        "UsageConfirmed",
    ]


async def test_the_same_action_sent_again_is_counted_once(
    client: AsyncClient, db_session: AsyncSession, student: UUID, quota: None
):
    """D207 case 3: the answer was lost on the way, and the student sends the same action."""
    operation = uuid4()
    first = await reserve_usage(db_session, student, REPLIES, operation_id=operation)
    again = await reserve_usage(db_session, student, REPLIES, operation_id=operation)
    await confirm_usage(db_session, first.id)
    await confirm_usage(db_session, first.id)
    paid = await reserve_usage(db_session, student, REPLIES, operation_id=operation)

    assert first == again
    assert (paid.id, paid.state) == (first.id, UsageState.CONFIRMED)
    assert (await allowance(client))["used"] == 1
    with pytest.raises(OperationIdConflictError):
        await reserve_usage(db_session, student, REPLIES, operation_id=operation, amount=2)


async def test_a_failed_action_can_be_tried_again_under_its_id(
    client: AsyncClient, db_session: AsyncSession, student: UUID, quota: None
):
    operation = uuid4()
    first = await reserve_usage(db_session, student, REPLIES, operation_id=operation)
    await release_usage(db_session, first.id)
    second = await reserve_usage(db_session, student, REPLIES, operation_id=operation)

    assert second == first
    assert (await allowance(client))["used"] == 1


async def test_only_the_service_that_ran_out_stops(client: AsyncClient, db_session: AsyncSession, student: UUID, quota: None):
    """D193: books, video and practice go on, and so do the other counted services."""
    await reserve_usage(db_session, student, REPLIES, operation_id=uuid4(), amount=9)

    with pytest.raises(QuotaExhaustedError) as refused:
        await reserve_usage(db_session, student, REPLIES, operation_id=uuid4(), amount=2)

    assert (refused.value.extra["limit"], refused.value.extra["remaining"]) == (10, 1)
    await reserve_usage(db_session, student, REPLIES, operation_id=uuid4())
    await reserve_usage(db_session, student, REVIEWS, operation_id=uuid4())
    for key in ("book.full_page", "video.recorded", "practice.question_bank"):
        await check_feature(db_session, student, key)


async def test_actions_at_the_same_moment_do_not_pass_the_quota(
    db_session: AsyncSession, test_db_engine: AsyncEngine, student: UUID, quota: None
):
    sessions = async_sessionmaker(test_db_engine, expire_on_commit=False)

    async def one() -> bool:
        async with sessions() as db:
            try:
                await reserve_usage(db, student, REPLIES, operation_id=uuid4(), amount=3)
            except QuotaExhaustedError:
                return False
        return True

    assert sum(await asyncio.gather(*(one() for _ in range(6)))) == 3


async def test_the_quota_starts_again_with_the_next_period_and_carries_nothing(
    client: AsyncClient, db_session: AsyncSession, quota: None
):
    student = UUID((await register(client)).json()["id"])
    await consented(db_session, student)
    first = await hold(db_session, student, Plan.PLUS)
    held = await reserve_usage(db_session, student, REPLIES, operation_id=uuid4(), amount=3)
    first.ends_at = datetime.now(UTC)
    await db_session.commit()
    await hold(db_session, student, Plan.PLUS, starts=0)

    # An action under way when the period ended is still settled, on the period it began in.
    await confirm_usage(db_session, held.id)

    assert (await allowance(client))["remaining"] == 10


async def test_without_a_number_use_is_counted_and_not_capped(client: AsyncClient, db_session: AsyncSession, student: UUID):
    await reserve_usage(db_session, student, REPLIES, operation_id=uuid4(), amount=500)

    assert await allowance(client) == {"unit": "reply", "limit": None, "used": 500, "remaining": None, "near_limit": False}


async def test_settling_the_other_way_is_refused(db_session: AsyncSession, student: UUID):
    released = await reserve_usage(db_session, student, REPLIES, operation_id=uuid4())
    confirmed = await reserve_usage(db_session, student, REPLIES, operation_id=uuid4())
    await release_usage(db_session, released.id)
    await confirm_usage(db_session, confirmed.id)

    with pytest.raises(UsageSettledError):
        await confirm_usage(db_session, released.id)
    with pytest.raises(UsageSettledError):
        await release_usage(db_session, confirmed.id)


async def test_reserving_checks_the_right_to_the_feature(client: AsyncClient, db_session: AsyncSession, student: UUID):
    with pytest.raises(FeatureNotInPlanError):
        await reserve_usage(db_session, student, MINUTES, operation_id=uuid4())
    with pytest.raises(ValueError):
        await reserve_usage(db_session, student, "book.library", operation_id=uuid4())
    with pytest.raises(ValueError):
        await reserve_usage(db_session, student, REPLIES, operation_id=uuid4(), amount=0)

    other = UUID((await register(client, "omar_12")).json()["id"])
    with pytest.raises(ConsentRequiredError):
        await reserve_usage(db_session, other, REPLIES, operation_id=uuid4())
    await consented(db_session, other)
    with pytest.raises(SubscriptionRequiredError):
        await reserve_usage(db_session, other, REPLIES, operation_id=uuid4())
