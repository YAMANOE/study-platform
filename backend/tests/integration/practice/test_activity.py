"""The record of study acts, and the lessons worked out from it."""

from datetime import date, datetime, timedelta
from uuid import UUID, uuid4

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.infrastructure.config.settings import settings
from src.modules.s01_identity.consent.constants import JORDAN_TIME
from src.modules.s01_identity.consent.models import Consent
from src.modules.s05_library.schemas import PreparedPageList
from src.modules.s08_practice import activity
from src.modules.s08_practice.activity import Act
from src.modules.s08_practice.models import StudentActivity, StudentLesson
from tests.integration.entitlements.helpers import subscribed
from tests.integration.library.conftest import BOOK, Shelf, shelf  # noqa: F401
from tests.integration.practice.test_api import Student, position, sheet
from tests.integration.skeleton.test_students import register, sign_in

PRACTICE = "/api/v1/practice"
PLACE = f"{PRACTICE}/book-place"
QUESTION = f"{BOOK}/p010/q1"
FIRST, SECOND, THIRD = date(2026, 12, 1), date(2026, 12, 2), date(2026, 12, 3)

pytestmark = pytest.mark.usefixtures("fresh_login_lockout")


async def acts(db: AsyncSession) -> list[tuple[int, str]]:
    found = await db.execute(select(StudentActivity.pdf_page, StudentActivity.act).order_by("pdf_page", "act"))
    return [(row.pdf_page, row.act) for row in found]


async def did(db: AsyncSession, student_id: UUID, act: Act, page: int, day: date) -> None:
    at = datetime(day.year, day.month, day.day, 16, tzinfo=JORDAN_TIME)
    await activity.record(db, student_id, act, BOOK, page, at, consented=True)


async def lesson(db: AsyncSession) -> list[tuple[date, date | None]]:
    found = await db.execute(select(StudentLesson.started_on, StudentLesson.completed_on))
    return [(row.started_on, row.completed_on) for row in found]


async def test_each_act_is_noted_once_a_day_for_its_page(
    client: AsyncClient,
    shelf: Shelf,  # noqa: F811
    db_session: AsyncSession,
):
    await shelf.load(db_session)
    await subscribed(client, db_session)
    student = Student(client, await sign_in(client))

    for page in (10, 11, 10):
        assert (await student.put(PLACE, {"book_id": BOOK, "page": page})).status_code == 200
    assert (await student.put(f"{PRACTICE}/explanation-position", position(1, activity_id=QUESTION))).status_code == 200
    assert (await student.put(f"{PRACTICE}/sheet", sheet(activity_id=QUESTION))).status_code == 200

    assert await acts(db_session) == [
        (10, "explanation_watched"),
        (10, "page_opened"),
        (10, "sheet_saved"),
        (11, "page_opened"),
    ]


async def test_a_clean_sheet_is_no_act(
    client: AsyncClient,
    shelf: Shelf,  # noqa: F811
    db_session: AsyncSession,
):
    await shelf.load(db_session)
    await subscribed(client, db_session)
    student = Student(client, await sign_in(client))

    clean = sheet(activity_id=QUESTION, strokes=[], typed=[])
    assert (await student.put(f"{PRACTICE}/sheet", clean)).status_code == 200

    assert await acts(db_session) == []


async def test_nothing_is_noted_without_consent(
    client: AsyncClient,
    shelf: Shelf,  # noqa: F811
    db_session: AsyncSession,
):
    """The trial lesson opens without one, and its place is saved (D246)."""
    shelf.describe(trial_lesson=10)
    await shelf.load(db_session)
    await register(client)
    student = Student(client, await sign_in(client))

    assert (await student.put(PLACE, {"book_id": BOOK, "page": 10})).status_code == 200

    assert await acts(db_session) == []


async def test_a_lesson_is_completed_by_every_page_and_an_answer(shelf: Shelf, db_session: AsyncSession):  # noqa: F811
    await shelf.load(db_session)
    one = uuid4()
    await did(db_session, one, Act.PAGE_OPENED, 10, FIRST)
    await did(db_session, one, Act.PAGE_OPENED, 11, FIRST)
    await activity.settle_lessons(db_session, FIRST)
    assert await lesson(db_session) == [(FIRST, None)]

    await did(db_session, one, Act.PAGE_OPENED, 12, SECOND)
    await activity.settle_lessons(db_session, SECOND)
    assert await lesson(db_session) == [(FIRST, None)]

    await did(db_session, one, Act.QUESTION_ANSWERED, 10, THIRD)
    await activity.settle_lessons(db_session, THIRD)
    await activity.settle_lessons(db_session, THIRD)
    assert await lesson(db_session) == [(FIRST, THIRD)]


async def test_a_lesson_without_a_prepared_page_is_started_and_the_count_goes_on(
    shelf: Shelf,  # noqa: F811
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
):
    await shelf.load(db_session)

    async def nothing_prepared(*_: object) -> PreparedPageList:
        return PreparedPageList(pages=[])

    monkeypatch.setattr(activity, "list_pages", nothing_prepared)
    one = uuid4()
    await did(db_session, one, Act.QUESTION_ANSWERED, 10, FIRST)
    await activity.settle_lessons(db_session, FIRST)
    await did(db_session, one, Act.PAGE_OPENED, 10, SECOND)
    await activity.settle_lessons(db_session, SECOND)

    assert await lesson(db_session) == [(FIRST, None)]


async def test_nothing_is_worked_out_about_a_student_who_withdrew(
    client: AsyncClient,
    shelf: Shelf,  # noqa: F811
    db_session: AsyncSession,
):
    await shelf.load(db_session)
    await subscribed(client, db_session)
    student_id = await db_session.scalar(select(Consent.student_id))
    assert student_id is not None
    await did(db_session, student_id, Act.PAGE_OPENED, 10, FIRST)
    consent = (await db_session.scalars(select(Consent))).one()
    consent.withdrawn_at, consent.withdrawn_by = datetime.now(JORDAN_TIME), "student"
    await db_session.flush()

    await activity.settle_lessons(db_session, FIRST)
    assert await lesson(db_session) == []

    consent.withdrawn_at = consent.withdrawn_by = None
    await db_session.flush()
    await activity.settle_lessons(db_session, FIRST)
    assert await lesson(db_session) == [(FIRST, None)]


async def test_old_acts_go_only_when_it_is_switched_on_and_the_lesson_stays(
    shelf: Shelf,  # noqa: F811
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
):
    await shelf.load(db_session)
    one, today = uuid4(), FIRST + timedelta(days=91)
    await did(db_session, one, Act.PAGE_OPENED, 10, FIRST)
    await did(db_session, one, Act.PAGE_OPENED, 11, SECOND)
    await activity.settle_lessons(db_session, SECOND)

    assert await activity.forget_old(db_session, today) == 0
    monkeypatch.setattr(settings, "ACTIVITY_PURGE_ENABLED", True)
    assert await activity.forget_old(db_session, today) == 1

    assert await acts(db_session) == [(11, "page_opened")]
    await activity.settle_lessons(db_session, SECOND)
    assert await lesson(db_session) == [(FIRST, None)]
