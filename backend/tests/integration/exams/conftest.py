import json
from collections.abc import AsyncIterator, Awaitable, Callable, Iterator
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from src.infrastructure.config.settings import settings
from src.interfaces.main import app
from src.modules.s07_quality.exam_release import ExamRelease
from src.modules.s09_exams.clock import current_time
from src.modules.s09_exams.publish import publish_exam
from tests.integration.entitlements.helpers import subscribed
from tests.integration.exams.helpers import Seat, Time, release, seat

Publish = Callable[..., Awaitable[str]]


@pytest.fixture
def time(a_session_per_request: AsyncClient, monkeypatch: pytest.MonkeyPatch) -> Iterator[Time]:
    # An hour of exam passes in a second here, so an hour of its requests falls into one minute of the throttle.
    monkeypatch.setattr(settings, "DEFAULT_RATE_LIMIT_LIMIT", 10_000)
    moving = Time()
    app.dependency_overrides[current_time] = lambda: moving.now
    yield moving


@pytest.fixture
def sessions(test_db_engine) -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(test_db_engine, class_=AsyncSession, expire_on_commit=False)


@pytest.fixture
def publish(sessions: async_sessionmaker[AsyncSession]) -> Publish:
    async def put(*, allow_unreviewed: bool = False, **more: Any) -> str:
        async with sessions() as db:
            made = ExamRelease.model_validate_json(json.dumps(release(**more)))
            done = await publish_exam(db, made, allow_unreviewed=allow_unreviewed)
            await db.commit()
        return done

    return put


@pytest.fixture
async def phone(
    time: Time, publish: Publish, a_session_per_request: AsyncClient, db_session: AsyncSession, fresh_login_lockout
) -> AsyncIterator[Seat]:
    """A student with a plan at a registered phone, and one exam to sit."""
    await subscribed(a_session_per_request, db_session)
    await publish()
    async with seat(time) as one:
        yield one
