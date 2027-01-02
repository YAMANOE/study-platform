"""A proven fault of the platform (D130): made good in full, without the student's allowance or another attempt."""

from datetime import timedelta

import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from src.modules.s09_exams.exceptions import FaultError
from src.modules.s09_exams.faults import close_fault, open_fault, record_fault
from src.modules.s09_exams.ledger import LEDGER
from src.modules.s09_exams.service import submit_due
from tests.integration.entitlements.helpers import events
from tests.integration.exams.conftest import Publish
from tests.integration.exams.helpers import Seat, Time, left

HOUR = 3600


async def test_twelve_minutes_are_made_good_in_full(phone: Seat, time: Time, db_session: AsyncSession):
    await phone.start()
    await phone.stay(10)
    failed_at = time.now
    time.pass_(minutes=12)

    report = await record_fault(db_session, failed_at, time.now, "test", "tester", time.now)
    back = await phone.open()

    assert (report.running, report.ran_out) == (1, 0)
    assert left(back) == (50 * 60, 300)
    assert [kind for kind, _, _ in await events(db_session, LEDGER, "PlatformFaultRecorded")] == ["PlatformFaultRecorded"]


async def test_one_recorded_after_the_student_came_back_gives_the_allowance_back(
    phone: Seat, time: Time, db_session: AsyncSession
):
    await phone.start()
    failed_at = time.now
    time.pass_(minutes=7)
    assert left(await phone.open()) == (58 * 60, 0)

    await record_fault(db_session, failed_at, time.now, "test", "tester", time.now)
    assert left(await phone.open()) == (HOUR, 300)
    # The same fault reported again is made good once.
    await record_fault(db_session, failed_at, time.now, "test", "tester", time.now)
    assert left(await phone.open()) == (HOUR, 300)


async def test_a_counted_school_exam_is_made_good_too(phone: Seat, publish: Publish, time: Time, db_session: AsyncSession):
    await publish(id="SCHOOL-1", counted_by_school=True)
    await phone.start("SCHOOL-1")
    failed_at = time.now
    time.pass_(minutes=8)
    await record_fault(db_session, failed_at, time.now, "test", "tester", time.now)

    assert left(await phone.open()) == (HOUR, 0)


async def test_while_one_is_open_no_time_runs_and_nothing_is_submitted(
    phone: Seat, time: Time, db_session: AsyncSession, sessions: async_sessionmaker[AsyncSession]
):
    await phone.start()
    await phone.choose("q1", "a")
    await phone.leave(59)
    failed_at = time.now
    time.pass_(minutes=20)
    await open_fault(db_session, failed_at, "test", "tester", time.now)

    assert await submit_due(sessions, time.now) == 0
    during = await phone.open()
    assert left(during) == (60, 300)
    assert during.json()["clock"]["stopped_by_fault"] is True
    time.pass_(minutes=5)
    await close_fault(db_session, time.now, time.now)

    after = await phone.open()
    assert left(after) == (60, 300)
    assert after.json()["clock"]["stopped_by_fault"] is False
    time.pass_(minutes=6)
    assert await submit_due(sessions, time.now) == 1


async def test_an_attempt_handed_in_before_it_was_recorded_is_counted_for_a_person(
    phone: Seat, time: Time, db_session: AsyncSession, sessions: async_sessionmaker[AsyncSession]
):
    await phone.start()
    failed_at = time.now + timedelta(minutes=50)
    time.pass_(minutes=80)
    assert await submit_due(sessions, time.now) == 1

    report = await record_fault(db_session, failed_at, time.now, "test", "tester", time.now)

    assert (report.running, report.ran_out) == (0, 1)
    assert (await phone.open()).json()["state"] == "submitted"


async def test_what_cannot_be_recorded(phone: Seat, time: Time, db_session: AsyncSession):
    now, later = time.now, time.now + timedelta(minutes=1)
    with pytest.raises(FaultError, match="no fault is open"):
        await close_fault(db_session, now, now)
    with pytest.raises(FaultError, match="future"):
        await open_fault(db_session, later, "test", "tester", now)
    with pytest.raises(FaultError, match="future"):
        await record_fault(db_session, now, later, "test", "tester", now)
    await open_fault(db_session, now, "test", "tester", now)
    with pytest.raises(FaultError, match="open already"):
        await open_fault(db_session, now, "test", "tester", now)
    with pytest.raises(FaultError, match="after it began"):
        await close_fault(db_session, now, now)
