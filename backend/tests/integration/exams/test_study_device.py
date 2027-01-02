"""An exam follows the one device the student studies on, and leaves it only with the password (D130, D160)."""

import asyncio
from uuid import uuid4

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from src.modules.s09_exams.ledger import LEDGER
from src.modules.s09_exams.models import Attempt
from src.modules.s09_exams.service import submit_due
from tests.integration.entitlements.helpers import events, said
from tests.integration.exams.helpers import STUDY, Seat, Time, left, seat
from tests.integration.skeleton.test_students import DEVICES, count, remove_device

ELSEWHERE = (409, "attempt_on_other_device")


async def moves(db: AsyncSession) -> int:
    return len(await events(db, LEDGER, "AttemptMoved"))


async def test_an_exam_starts_only_on_the_study_device(phone: Seat, time: Time, db_session: AsyncSession):
    async with seat(time, device="Tablet") as tablet:
        assert (await tablet.study_here(password=None)).status_code == 200

        refused = await phone.start()

        assert said(refused) == (409, "study_on_another_device")
        assert refused.json()["message"].startswith("دراستك مفتوحة على جهاز آخر")
        assert await count(db_session, Attempt) == 0
        assert (await tablet.start()).status_code == 201


async def test_starting_takes_a_free_place_and_a_refused_start_takes_none(phone: Seat, time: Time):
    assert said(await phone.start("NOPE")) == (404, "exam_not_found")
    assert (await phone.client.get(STUDY)).json()["active_device"] is None

    await phone.start()

    assert (await phone.client.get(STUDY)).json()["here"] is True


async def test_looking_from_another_device_takes_no_place(phone: Seat, time: Time):
    async with seat(time, device=None) as unknown:
        await phone.start()
        unknown.attempt = phone.attempt

        assert said(await unknown.open()) == ELSEWHERE

        assert (await unknown.client.get(STUDY)).json()["registered"] is False
        assert (await phone.choose("q1", "a")).status_code == 200


async def test_study_does_not_leave_a_running_exam_without_the_password(phone: Seat, time: Time, db_session: AsyncSession):
    """An open account on the family's tablet must not be enough to stop an exam."""
    async with seat(time, device="Tablet") as tablet:
        await phone.start()
        tablet.attempt = phone.attempt
        seen = (await tablet.client.get(STUDY)).json()
        assert (seen["password_needed"], seen["password_reason"]) == (True, "running_exam")

        assert said(await tablet.study_here(password=None)) == (403, "study_confirmation_required")
        assert said(await tablet.study_here(password="not it")) == (403, "password_incorrect")
        assert said(await tablet.take()) == (409, "study_on_another_device")

        # The phone goes on, and nothing moved.
        assert (await phone.choose("q1", "a")).status_code == 200
        assert await moves(db_session) == 0
        await phone.submit()
        assert (await tablet.study_here(password=None)).status_code == 200


async def test_with_the_password_it_moves_once_however_often_it_is_sent(phone: Seat, time: Time, db_session: AsyncSession):
    async with seat(time, device="Tablet") as tablet:
        await phone.start()
        await phone.choose("q1", "b")
        tablet.attempt = phone.attempt
        time.pass_(minutes=3)
        operation = uuid4()

        first = await tablet.move(operation)
        again = await tablet.take(operation)
        another = await tablet.take()

        assert [one.status_code for one in (first, again, another)] == [200, 200, 200]
        assert left(first) == left(again) == left(another) == (57 * 60, 300)
        assert first.json()["answers"][0]["option_id"] == "b"
        assert await moves(db_session) == 1
        for refused in (await phone.open(), await phone.here(), await phone.choose("q1", "a", 9), await phone.mark("q1")):
            assert said(refused) == ELSEWHERE
        assert said(await phone.submit()) == ELSEWHERE

        # Sent again after the exam went back to the phone, it does not take it a second time.
        assert (await phone.move()).status_code == 200
        assert said(await tablet.take(operation)) == ELSEWHERE
        assert await moves(db_session) == 2
        assert (await phone.choose("q1", "a", 9)).status_code == 200


async def test_study_moved_and_the_exam_not_opened_yet(phone: Seat, time: Time, db_session: AsyncSession):
    """From «أجهزتي», with the password. Neither device answers until the attempt is opened on one of them."""
    async with seat(time, device="Tablet") as tablet:
        await phone.start()
        tablet.attempt = phone.attempt
        assert (await tablet.study_here()).status_code == 200

        assert said(await phone.choose("q1", "a")) == ELSEWHERE
        assert said(await phone.here()) == ELSEWHERE
        assert said(await tablet.choose("q1", "a")) == ELSEWHERE
        # Typed already, so the attempt follows without it.
        assert (await tablet.take()).status_code == 200
        assert (await tablet.choose("q1", "a", 2)).status_code == 200


async def test_study_that_came_without_the_password_is_not_enough(phone: Seat, time: Time, db_session: AsyncSession):
    """The exam's device was removed, and the next one took the free place by studying."""
    async with seat(time, device="Tablet") as tablet:
        await phone.start()
        tablet.attempt = phone.attempt
        listed = (await tablet.client.get(DEVICES)).json()["devices"]
        phone_id = next(one["id"] for one in listed if one["name"] == "Phone")
        assert (await remove_device(tablet.client, tablet.csrf, phone_id)).status_code == 200

        refused = await tablet.take()

        assert said(refused) == (403, "study_confirmation_required")
        assert "كلمة المرور" in refused.json()["message"]
        # A refused move leaves no trace, the free place included.
        assert (await tablet.client.get(STUDY)).json()["active_device"] is None
        assert await moves(db_session) == 0
        assert (await tablet.move()).status_code == 200


async def test_a_study_move_and_an_answer_at_the_same_moment(phone: Seat, time: Time):
    """An answer lands before the move or not at all, and what was confirmed is on the tablet."""
    async with seat(time, device="Tablet") as tablet:
        await phone.start()
        tablet.attempt = phone.attempt

        *saves, moved = await asyncio.gather(*(phone.choose("q1", one, at + 1) for at, one in enumerate("abcd")), tablet.move())

        assert moved.status_code == 200
        assert {one.status_code for one in saves} <= {200, 409}
        confirmed = max((one.json() for one in saves if one.status_code == 200), key=lambda one: one["sequence"], default=None)
        stored = (await tablet.open()).json()["answers"]
        assert [one["option_id"] for one in stored] == ([confirmed["option_id"]] if confirmed else [])


async def test_an_exam_starting_while_study_moves_away(phone: Seat, time: Time):
    """Of the two one wins: an exam under way is never left without the password."""
    async with seat(time, device="Tablet") as tablet:
        await phone.study_here(password=None)

        started, moved = await asyncio.gather(phone.start(), tablet.study_here(password=None))

        assert (started.status_code, moved.status_code) in {(201, 403), (409, 200)}


async def test_the_time_ends_while_study_is_elsewhere(
    phone: Seat, time: Time, db_session: AsyncSession, sessions: async_sessionmaker[AsyncSession]
):
    async with seat(time, device="Tablet") as tablet:
        await phone.start()
        await tablet.study_here()
        time.pass_(minutes=66)

        assert await submit_due(sessions, time.now) == 1
        seen = await phone.open()

        # The receipt opens anywhere: the exam is over.
        assert seen.json()["receipt"]["submitted_by"] == "time"
        assert (await phone.result()).status_code == 200


async def test_the_allowance_does_not_grow_by_moving_there_and_back(phone: Seat, time: Time):
    async with seat(time, device="Tablet") as tablet:
        await phone.start()
        tablet.attempt = phone.attempt
        time.pass_(minutes=2)
        assert left(await phone.open()) == (60 * 60, 180)

        for one in (tablet, phone):
            time.pass_(minutes=1)
            assert (await one.move()).status_code == 200

        assert left(await phone.open()) == (58 * 60, 180)
