"""What the screens around the paper read: the lessons of an exam, and where a running one stands."""

from datetime import datetime, timedelta

from tests.integration.entitlements.helpers import said
from tests.integration.exams.conftest import Publish
from tests.integration.exams.helpers import Seat, Time, question, seat

LESSONS = [{"book_id": "MT11_SE1", "first_page": 6}, {"book_id": "MT11_SE1", "first_page": 14}]


def moment(text: str) -> datetime:
    return datetime.fromisoformat(text)


async def test_the_lessons_are_named_before_and_each_questions_own_only_after(phone: Seat, publish: Publish):
    questions = [question(1, lesson=LESSONS[1]), question(2)]
    assert await publish(id="TEST-2", lessons=LESSONS, questions=questions) == "added"
    assert await publish(id="TEST-2", lessons=LESSONS, questions=questions) == "unchanged"
    await publish(id="TEST-3", kind="lesson", lesson=LESSONS[0])

    assert (await phone.get("/TEST-1")).json()["lessons"] == []
    assert (await phone.get("/TEST-2")).json()["lessons"] == LESSONS
    assert (await phone.get("/TEST-3")).json()["lessons"] == LESSONS[:1]
    started = await phone.start("TEST-2")
    assert '"lesson"' not in started.text
    await phone.submit()
    result = (await phone.result()).json()
    assert [one["lesson"] for one in result["questions"]] == [LESSONS[1], None]
    assert result["started_at"] <= result["receipt"]["submitted_at"]


async def test_the_place_in_the_book_is_told_only_after(phone: Seat, publish: Publish):
    place = {"book_id": "MT11_SE1", "page": 8, "boxes": [[0.1, 0.2, 0.9, 0.35]]}
    page_alone = {"book_id": "MT11_SE1", "page": 9}
    questions = [question(1, place=place), question(2, place=page_alone), question(3)]
    assert await publish(id="TEST-2", questions=questions) == "added"
    assert await publish(id="TEST-2", questions=questions) == "unchanged"

    started = await phone.start("TEST-2")

    assert '"place"' not in started.text + (await phone.open()).text + (await phone.get("/TEST-2")).text
    assert "MT11_SE1" not in started.text
    submitted = await phone.submit()
    assert '"place"' not in submitted.text
    assert [one["place"] for one in (await phone.result()).json()["questions"]] == [place, page_alone | {"boxes": []}, None]


async def test_where_a_running_exam_stands(phone: Seat, time: Time):
    assert (await phone.get("/TEST-1")).json()["attempt"] is None
    clock = (await phone.start()).json()["clock"]
    assert moment(clock["ends_at"]) == time.now + timedelta(hours=1)
    await phone.choose("q1", "a")
    await phone.stay(10)

    [listed] = (await phone.get()).json()["exams"]
    running = listed["attempt"]["running"]
    assert running == (await phone.get("/TEST-1")).json()["attempt"]["running"]
    assert (running["remaining_ms"], running["answered"], running["other_device"]) == (50 * 60_000, 1, False)
    assert moment(running["ends_at"]) == time.now + timedelta(minutes=50)

    # A lost connection stops the clock for the one who comes back, and gives nothing to another device.
    time.pass_(minutes=2)
    async with seat(time, device="Tablet") as tablet:
        there = (await tablet.get("/TEST-1")).json()["attempt"]["running"]
        here = (await phone.get("/TEST-1")).json()["attempt"]["running"]
        assert (there["remaining_ms"], there["other_device"]) == (48 * 60_000, True)
        assert (here["remaining_ms"], here["other_device"]) == (50 * 60_000, False)

        # Looking changed nothing.
        assert (await phone.open()).json()["clock"]["remaining_ms"] == 50 * 60_000
    await phone.submit()
    assert (await phone.get("/TEST-1")).json()["attempt"]["running"] is None


async def test_the_list_says_nothing_of_the_paper(phone: Seat):
    await phone.start()
    assert "SECRET" not in (await phone.get()).text
    assert said(await phone.result()) == (409, "not_submitted")
