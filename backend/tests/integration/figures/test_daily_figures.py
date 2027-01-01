"""The daily figures: who is counted, of what, and when a day is complete."""

from datetime import UTC, date, datetime, timedelta
from uuid import UUID

import pytest
from httpx import AsyncClient
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from src.modules.s01_identity.consent.constants import JORDAN_TIME
from src.modules.s01_identity.ledger import LEDGER
from src.modules.s01_identity.student.constants import ACCOUNT_MARKED, AccountKind
from src.modules.s01_identity.student.models import Student
from src.modules.s01_identity.student.service import mark_account
from src.modules.s08_practice import activity
from src.modules.s08_practice.activity import Act, record
from src.modules.s16_admin.figures.models import DailyFigure
from src.modules.s16_admin.figures.service import count_due
from tests.integration.library.conftest import BOOK, Shelf, shelf  # noqa: F401
from tests.integration.skeleton.test_students import register, sign_in

DAY = date(2026, 12, 1)

Sessions = async_sessionmaker[AsyncSession]


@pytest.fixture
def sessions(test_db_engine) -> Sessions:
    return async_sessionmaker(test_db_engine, class_=AsyncSession, expire_on_commit=False)


def at(day: date, hour: int = 16) -> datetime:
    return datetime(day.year, day.month, day.day, hour, tzinfo=JORDAN_TIME)


async def student(
    client: AsyncClient, db: AsyncSession, username: str, grade: int, kind: AccountKind = AccountKind.REAL
) -> UUID:
    """One whose account was made on ``DAY``."""
    student_id = UUID((await register(client, username, grade=grade)).json()["id"])
    await mark_account(db, student_id, kind)
    await db.execute(update(Student).where(Student.id == student_id).values(created_at=at(DAY, 0)))
    await db.commit()

    return student_id


async def figures(db: AsyncSession, day: date, scope: str = "all") -> dict[str, tuple[int, int | None, int, bool]]:
    found = await db.scalars(
        select(DailyFigure).where(DailyFigure.day == day, DailyFigure.scope == scope).execution_options(populate_existing=True)
    )
    return {one.figure: (one.top, one.base, one.students, one.complete) for one in found}


async def test_real_students_alone_are_counted(client: AsyncClient, db_session: AsyncSession, sessions: Sessions):
    eleven, twelve = await student(client, db_session, "one_11", 11), await student(client, db_session, "one_12", 12)
    demo = await student(client, db_session, "demo_x", 12, AccountKind.DEMO)
    tester = await student(client, db_session, "test_x", 11, AccountKind.TEST)
    for one in (eleven, twelve, demo, tester):
        await record(db_session, one, Act.PAGE_OPENED, BOOK, 10, at(DAY), consented=True)
    await record(db_session, twelve, Act.QUESTION_ANSWERED, BOOK, 10, at(DAY), consented=True)
    await db_session.commit()

    await count_due(sessions, at(DAY, 20))

    assert await figures(db_session, DAY) == {
        "accounts_new": (2, None, 2, False),
        "students_active": (2, None, 2, False),
        "students_answering": (1, 2, 2, False),
    }
    assert (await figures(db_session, DAY, "grade=11"))["students_answering"] == (0, 1, 1, False)
    assert (await figures(db_session, DAY, "grade=12"))["students_answering"] == (1, 1, 1, False)


async def test_days_that_were_missed_are_counted_and_closed(
    client: AsyncClient,
    shelf: Shelf,  # noqa: F811
    db_session: AsyncSession,
    sessions: Sessions,
):
    await shelf.load(db_session)
    one = await student(client, db_session, "one_12", 12)
    for page in (10, 11, 12):
        await record(db_session, one, Act.PAGE_OPENED, BOOK, page, at(DAY), consented=True)
    await record(db_session, one, Act.SHEET_SAVED, BOOK, 10, at(DAY + timedelta(days=2)), consented=True)
    await db_session.commit()

    assert await count_due(sessions, at(DAY + timedelta(days=1))) == 2
    assert await count_due(sessions, at(DAY + timedelta(days=1))) == 1
    assert await count_due(sessions, at(DAY + timedelta(days=8))) == 8

    first = await figures(db_session, DAY)
    assert first["lessons_started"] == (1, None, 1, True)
    assert first["lessons_completed"] == (0, None, 0, True)
    assert first["lessons_completed_in_7_days"] == (1, 1, 1, True)
    assert (await figures(db_session, DAY + timedelta(days=2)))["lessons_completed"] == (1, None, 1, True)
    assert "lessons_started" not in await figures(db_session, DAY + timedelta(days=8))


async def test_a_day_that_fails_keeps_no_other_back_and_is_counted_later(
    client: AsyncClient,
    shelf: Shelf,  # noqa: F811
    db_session: AsyncSession,
    sessions: Sessions,
    monkeypatch: pytest.MonkeyPatch,
):
    await shelf.load(db_session)
    one = await student(client, db_session, "one_12", 12)
    bad, after = DAY + timedelta(days=1), DAY + timedelta(days=2)
    for day in (DAY, bad, after):
        await record(db_session, one, Act.PAGE_OPENED, BOOK, 10, at(day), consented=True)
    await db_session.commit()
    await count_due(sessions, at(DAY))
    settle = activity.settle_lessons

    async def breaks(db: AsyncSession, day: date) -> None:
        await settle(db, day)
        if day == bad:
            raise TypeError

    monkeypatch.setattr(activity, "settle_lessons", breaks)
    assert await count_due(sessions, at(after + timedelta(days=1))) == 3

    assert await figures(db_session, bad) == {}
    assert (await figures(db_session, after))["students_active"] == (1, None, 1, True)
    monkeypatch.undo()
    assert await count_due(sessions, at(after + timedelta(days=1))) == 2
    assert (await figures(db_session, bad))["students_active"] == (1, None, 1, True)
    assert await count_due(sessions, at(after + timedelta(days=1))) == 1


async def test_an_act_after_midnight_in_jordan_is_of_the_new_day(
    client: AsyncClient, db_session: AsyncSession, sessions: Sessions
):
    one = await student(client, db_session, "one_12", 12)
    await record(db_session, one, Act.PAGE_OPENED, BOOK, 10, datetime(2026, 12, 1, 21, 30, tzinfo=UTC), consented=True)
    await db_session.commit()

    await count_due(sessions, at(DAY + timedelta(days=1)))

    assert (await figures(db_session, DAY))["students_active"][0] == 0
    assert (await figures(db_session, DAY + timedelta(days=1)))["students_active"][0] == 1


@pytest.mark.usefixtures("fresh_login_lockout")
async def test_a_mark_is_an_event_and_no_answer_shows_it(client: AsyncClient, db_session: AsyncSession):
    assert (await register(client, account_kind="demo")).status_code == 422
    student_id = UUID((await register(client)).json()["id"])
    for _ in range(2):
        await mark_account(db_session, student_id, AccountKind.TEST)
    await db_session.commit()

    marked = await db_session.scalar(select(func.count()).where(LEDGER.outbox.c.event_type == ACCOUNT_MARKED))
    assert marked == 1
    await sign_in(client)
    assert "account_kind" not in (await client.get("/api/v1/students/me")).json()
