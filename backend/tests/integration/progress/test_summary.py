"""«لوحتي» and «موادي» over HTTP, against docs/api-student-summary.md. It is Tuesday 29 December 2026, 12:00 in Jordan."""

import asyncio
from collections.abc import AsyncIterator
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import pytest
from httpx import AsyncClient, Response
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.modules.s01_identity.consent.models import Consent
from src.modules.s01_identity.student.models import Student
from src.modules.s01_identity.user.models import User
from src.modules.s04_entitlements.catalogue import Plan
from src.modules.s04_entitlements.models import Entitlement
from src.modules.s05_library.models import BookPage
from src.modules.s08_practice.models import BankAttempt, BookPlace, ExplanationPosition, HelpOpening, Sheet
from src.modules.s11_progress.planner.constants import JORDAN
from src.modules.s11_progress.planner.models import PlanTask
from tests.integration.entitlements.helpers import hold, said, subscribed
from tests.integration.exams.conftest import Publish, publish, sessions, time  # noqa: F401
from tests.integration.exams.helpers import Seat, Time, question, seat
from tests.integration.library.conftest import Shelf, png, shelf  # noqa: F401
from tests.integration.planner.conftest import SUMS, SUMS_WORK, TALES, fill
from tests.integration.question_bank import helpers as bank

PROGRESS = "/api/v1/progress"
TODAY = date(2026, 12, 29)
CALLS = ("home", "practice", "tasks", "books", f"books/{SUMS}", "exams")
EMPTY_SHEET = {"strokes": [], "typed": []}
WRITTEN = {"strokes": [], "typed": ["x=2"]}


def at(day: date | int, hour: int = 12, minute: int = 0) -> datetime:
    """On the wall in Jordan. A number is so many days ago."""
    when = TODAY - timedelta(days=day) if isinstance(day, int) else day
    return datetime(when.year, when.month, when.day, hour, minute, tzinfo=JORDAN)


class Me:
    """A signed-in student, and what is on the record of theirs."""

    def __init__(self, one: Seat, student_id: UUID, db: AsyncSession) -> None:
        self.seat, self.id, self.db = one, student_id, db

    async def ask(self, path: str, **params: Any) -> Response:
        return await self.seat.client.get(f"{PROGRESS}/{path}", params=params)

    async def get(self, path: str, **params: Any) -> Any:
        answer = await self.ask(path, **params)
        assert answer.status_code == 200, answer.text
        return answer.json()

    async def put(self, *rows: Any) -> None:
        self.db.add_all(rows)
        await self.db.commit()

    async def answered(
        self,
        when: datetime,
        *,
        right: bool = True,
        solved: datetime | None = None,
        hints: int = 0,
        book: str = SUMS,
        lesson: int = 4,
    ) -> BankAttempt:
        """``right`` is the first answer; ``solved`` is when a later one was right."""
        solved_at = when if right else solved
        name = uuid4().hex[:8]
        row = BankAttempt(
            student_id=self.id,
            question_id=f"q-{name}",
            question_version=1,
            activity_id=f"{book}/p{lesson:03d}/bank.{name}",
            book_id=book,
            lesson_first_page=lesson,
            asked_as="practice",
            given_at=when,
            # Not the day it counts on: it moves with every later look.
            touched_at=at(0),
            tries=1 if right else 2,
            first_option="a",
            first_correct=right,
            first_with_hints=hints,
            first_answered_at=when,
            last_option="a",
            solved_at=solved_at,
            solved_with_hints=hints if solved_at else None,
            finished_at=solved_at,
        )
        await self.put(row)
        return row

    async def opened(self, activity: str, what: str, when: datetime | None = None) -> None:
        await self.put(
            HelpOpening(student_id=self.id, activity_id=activity, help=what, content_version=1, opened_at=when or at(1))
        )

    async def wrote(self, activity: str, content: dict[str, Any] | None = None) -> None:
        await self.put(Sheet(student_id=self.id, activity_id=activity, content=content or WRITTEN, revision=1, saved_at=at(1)))

    async def stopped(self, book: str, page: int, when: datetime, activity: str | None = None) -> None:
        view = "sheet" if activity else None
        await self.put(
            BookPlace(student_id=self.id, book_id=book, pdf_page=page, activity_id=activity, view=view, saved_at=when)
        )

    async def planned(self, day: date, minutes: int = 45, done: bool = False, **more: Any) -> None:
        fields = {"page": 4, "last_page": 12, "lesson_first_page": 4, "origin": "student", "book_id": SUMS, **more}
        ticked = {"done_at": at(day), "done_by": "student"} if done else {}
        await self.put(
            PlanTask(id=uuid4(), student_id=self.id, minutes=minutes, created_at=at(30), day=day, **fields, **ticked)
        )


async def id_of(db: AsyncSession, username: str) -> UUID:
    found = await db.scalar(select(Student.id).join(User, User.id == Student.account_id).where(User.username == username))
    assert found is not None
    return found


@pytest.fixture
async def me(
    time: Time,  # noqa: F811
    shelf: Shelf,  # noqa: F811
    a_session_per_request: AsyncClient,
    db_session: AsyncSession,
    fresh_login_lockout,
) -> AsyncIterator[Me]:
    """With Basic, in grade 11, whose library has two subjects and three books."""
    await fill(shelf, db_session)
    await subscribed(a_session_per_request, db_session)
    async with seat(time) as one:
        yield Me(one, await id_of(db_session, "ahmad_11"), db_session)


# --- who may read -------------------------------------------------------------------------------------------------


async def test_a_new_student_reads_nothing_where_there_is_nothing(me: Me):
    home = await me.get("home")
    assert home.pop("books") == [
        {
            "book_id": book,
            "subject": title,
            "kind": kind,
            "grade": 11,
            "semester": 1,
            "page_count": 40,
            "place": None,
        }
        for book, title, kind in (
            (SUMS, "جمع", "student_book"),
            (SUMS_WORK, "جمع", "workbook"),
            (TALES, "حكايات", "student_book"),
        )
    ]
    assert home == {
        "today": "2026-12-29",
        "stopped": None,
        "today_tasks": [],
        "tasks": None,
        "practice": None,
        "exams": [],
        "more_exams": False,
    }

    practice = await me.get("practice")
    assert (practice["began_on"], practice["days"], practice["rows"], practice["most_wrong"]) == (None, [], [], [])
    assert (await me.get("tasks"))["days"] == []
    assert (await me.get("exams"))["exams"] == []
    assert {one["state"] for one in (await me.get(f"books/{SUMS}"))["lessons"]} == {"not_started"}


async def test_home_and_books_need_consent_alone_and_the_details_a_plan(me: Me, shelf: Shelf):  # noqa: F811
    await me.answered(at(0))
    await me.db.execute(delete(Entitlement))
    await me.db.commit()
    codes = {path: said(await me.ask(path)) for path in CALLS}
    refused = (403, "subscription_required")
    assert codes == dict.fromkeys(CALLS, refused) | {"home": (200, None), "books": (200, None)}

    # A plan that ended leaves the student their own work (D196).
    await hold(me.db, me.id, Plan.BASIC, starts=-60, ends=-30)
    assert {(await me.ask(path)).status_code for path in CALLS} == {200}

    await me.db.execute(delete(Consent))
    await me.db.commit()
    assert {said(await me.ask(path)) for path in CALLS} == {(403, "consent_required")}


async def test_nobody_signed_in_reads_nothing(me: Me, a_session_per_request: AsyncClient):
    a_session_per_request.cookies.clear()
    assert {(await a_session_per_request.get(f"{PROGRESS}/{path}")).status_code for path in CALLS} == {401}


async def test_nothing_of_another_student_is_shown(me: Me, publish: Publish, a_session_per_request: AsyncClient):  # noqa: F811
    before = {path: await me.get(path) for path in CALLS}
    await subscribed(a_session_per_request, me.db, "other_1")
    await publish()
    async with seat(me.seat.time, "other_1") as theirs:
        other = Me(theirs, await id_of(me.db, "other_1"), me.db)
        attempt = await other.answered(at(0), right=False)
        await other.opened(attempt.activity_id, "solution")
        await other.wrote(f"{SUMS}/p004/q1")
        await other.opened(f"{SUMS}/p004/q1", "hint_1")
        await other.stopped(SUMS, 9, at(0))
        await other.planned(TODAY, done=True)
        await theirs.start()
        await theirs.submit()
        assert len((await other.get("home"))["exams"]) == 1

    assert {path: await me.get(path) for path in CALLS} == before


# --- practice -----------------------------------------------------------------------------------------------------


def counts(one: dict[str, Any]) -> tuple[int, int, int, int]:
    return one["right"], one["alone"], one["with_help"], one["wrong"]


async def test_a_day_begins_at_midnight_in_jordan(me: Me):
    await me.answered(at(0, 0, 0))
    await me.answered(at(1, 23, 59), right=False)
    await me.answered(at(6, 0, 0))
    await me.answered(at(7, 23, 59))

    days = (await me.get("home"))["practice"]["days"]
    assert [(one["first"], *counts(one)) for one in days["points"]] == [
        ("2026-12-23", 1, 1, 0, 0),
        ("2026-12-24", 0, 0, 0, 0),
        ("2026-12-25", 0, 0, 0, 0),
        ("2026-12-26", 0, 0, 0, 0),
        ("2026-12-27", 0, 0, 0, 0),
        ("2026-12-28", 0, 0, 0, 1),
        ("2026-12-29", 1, 1, 0, 0),
    ]
    assert (days["first"], days["last"], *counts(days)) == ("2026-12-23", "2026-12-29", 2, 2, 0, 1)
    # The answer of a minute before belongs to the days before.
    assert (counts(days["previous"]), days["change"]) == ((1, 1, 0, 0), 1)


async def test_the_day_turns_while_it_is_still_the_day_before_in_utc(me: Me):
    await me.answered(at(TODAY + timedelta(days=1), 0, 30))
    assert (await me.get("home"))["practice"]["days"]["right"] == 0

    me.seat.time.now = datetime(2026, 12, 29, 21, 45, tzinfo=UTC)
    home = await me.get("home")
    assert (home["today"], home["practice"]["days"]["points"][-1]["right"]) == ("2026-12-30", 1)


async def test_eight_weeks_end_today_and_the_last_one_is_the_seven_days(me: Me):
    for ago in (0, 6, 7, 55, 56, 111, 112):
        await me.answered(at(ago))

    practice = (await me.get("home"))["practice"]
    weeks = practice["weeks"]
    assert [one["right"] for one in weeks["points"]] == [1, 0, 0, 0, 0, 0, 1, 2]
    assert (weeks["points"][0]["first"], weeks["points"][0]["last"]) == ("2026-11-04", "2026-11-10")
    assert (weeks["right"], weeks["previous"]["right"], weeks["change"]) == (4, 2, 2)
    assert practice["days"]["right"] == weeks["points"][-1]["right"]


async def test_there_is_no_change_against_days_before_the_student_began(me: Me):
    await me.answered(at(3))
    practice = (await me.get("home"))["practice"]
    assert [(practice[one]["previous"], practice[one]["change"]) for one in ("days", "weeks")] == [(None, None)] * 2


async def test_the_first_answer_decides_and_help_is_told_apart(me: Me):
    await me.answered(at(0))
    await me.answered(at(0), hints=1)
    shown_before = await me.answered(at(0, 11))
    await me.opened(shown_before.activity_id, "solution", at(1))
    looked_after = await me.answered(at(0, 11))
    await me.opened(looked_after.activity_id, "solution", at(0, 11, 30))
    # Wrong on Monday, and right at another try on Tuesday: one wrong answer, on Monday.
    await me.answered(at(1), right=False, solved=at(0))
    given_up = await me.answered(at(1), right=False)
    given_up.solution_opened_at = given_up.finished_at = at(0)
    await me.db.commit()

    monday, tuesday = (await me.get("home"))["practice"]["days"]["points"][-2:]
    assert [counts(one) for one in (monday, tuesday)] == [(0, 0, 0, 2), (4, 2, 2, 0)]
    assert (monday["solution_opened"], monday["solved_later"], monday["wrong_in_exams"]) == (1, 1, 0)


async def test_the_answers_by_day_subject_and_lesson(me: Me):
    await me.answered(at(0))
    await me.answered(at(0), right=False)
    await me.answered(at(0), right=False, lesson=13)
    await me.answered(at(1), right=False, lesson=13)
    await me.answered(at(1), hints=2, book=TALES, lesson=5)

    found = await me.get("practice")
    assert (found["first"], found["last"], found["began_on"]) == ("2026-12-23", "2026-12-29", "2026-12-28")
    assert counts(found["count"]) == (2, 1, 1, 3)
    assert [counts(one) for one in found["days"][-2:]] == [(1, 0, 1, 1), (1, 1, 0, 2)]
    assert {one["subject"]: counts(one) for one in found["subjects"]} == {"جمع": (1, 1, 0, 3), "حكايات": (1, 0, 1, 0)}
    most_wrong = [(one["lesson"]["lesson_name"], one["wrong"], one["can_practise"]) for one in found["most_wrong"]]
    assert most_wrong == [("درس 2", 2, False), ("درس 1", 1, False)]
    rows = [(one["day"], one["book_id"], one["first_page"], *counts(one)) for one in found["rows"]]
    assert rows == [
        ("2026-12-29", SUMS, 4, 1, 1, 0, 1),
        ("2026-12-29", SUMS, 13, 0, 0, 0, 1),
        ("2026-12-28", SUMS, 13, 0, 0, 0, 1),
        ("2026-12-28", TALES, 5, 1, 0, 1, 0),
    ]

    paged = [await me.get("practice", page=page, items_per_page=3) for page in (1, 2, 3)]
    assert [row for one in paged for row in one["rows"]] == found["rows"]
    assert [(one["total"], one["has_more"], len(one["rows"])) for one in paged] == [(4, True, 3), (4, False, 1), (4, False, 0)]

    tales = await me.get("practice", subject="حكايات")
    assert (counts(tales["count"]), len(tales["rows"]), len(tales["subjects"])) == ((1, 0, 1, 0), 1, 2)
    assert (await me.get("practice", subject="لا شيء"))["rows"] == []
    monday = await me.get("practice", first="2026-12-28", last="2026-12-28")
    assert (len(monday["days"]), counts(monday["count"])) == (1, (1, 0, 1, 1))


async def test_the_answers_of_an_exam_count_on_the_day_it_was_handed_in(me: Me, publish: Publish):  # noqa: F811
    lesson = {"book_id": SUMS, "first_page": 13}
    await publish(id="UNIT", lessons=[lesson], questions=[question(1, lesson=lesson), question(2), question(3), question(4)])
    await me.answered(at(0), right=False, lesson=13)
    await me.seat.start("UNIT")
    for number, option in ((1, "b"), (2, "a"), (3, "b")):  # 1 and 3 wrong, 2 right, 4 left blank.
        await me.seat.choose(f"q{number}", option)
    assert counts((await me.get("home"))["practice"]["days"]) == (0, 0, 0, 1)
    await me.seat.submit()

    today = (await me.get("home"))["practice"]["days"]["points"][-1]
    assert (*counts(today), today["right_in_exams"], today["wrong_in_exams"]) == (1, 1, 0, 3, 1, 2)

    found = await me.get("practice")
    named, unnamed = found["rows"]
    # The same lesson's practice and exam questions are one row; those that name no lesson are another.
    assert (named["first_page"], named["wrong"], named["wrong_in_exams"]) == (13, 2, 1)
    assert (unnamed["subject"], unnamed["book_id"], unnamed["lesson"], *counts(unnamed)) == (
        "الرياضيات",
        None,
        None,
        1,
        1,
        0,
        1,
    )
    assert [one["first_page"] for one in found["most_wrong"]] == [13]


@pytest.mark.parametrize("path", ["practice", "tasks"])
async def test_days_that_make_no_sense_are_refused(me: Me, path: str):
    for days in (
        {"first": "2026-12-29"},
        {"last": "2026-12-29"},
        {"first": "2026-12-29", "last": "2026-12-28"},
        {"first": "2026-01-01", "last": "2026-12-29"},
        {"first": "0001-01-01", "last": "0001-01-02"},
        {"first": "9999-12-30", "last": "9999-12-31"},
    ):
        assert said(await me.ask(path, **days)) == (422, "summary_days"), days
    assert (await me.ask(path, first="2026-10-29", last="2026-12-29")).status_code == 200


async def test_a_real_answer_is_on_the_home(me: Me, shelf: Shelf, tmp_path: Path):  # noqa: F811
    """From the question to the chart, on today's clock: the bank takes no other."""
    me.seat.time.now = datetime.now(UTC)
    for old in (*shelf.records.iterdir(), *shelf.pages.iterdir()):
        old.unlink()
    for page in (10, 11, 12):
        shelf.put(page)
    await bank.fill_library(shelf, me.db)
    (tmp_path / "sets").mkdir()
    await bank.Sets(tmp_path / "sets").load(me.db, [bank.question(1)])

    async def post(what: str, **body: Any) -> Any:
        headers = {"X-CSRF-Token": me.seat.csrf, "Idempotency-Key": str(uuid4())}
        answer = await me.seat.client.post(f"/api/v1/practice/bank/{what}", json=body, headers=headers)
        assert answer.status_code == 200, answer.text
        return answer.json()

    given = (await post("next", book_id="TEST_SE1", first_page=10))["question"]["attempt_id"]
    assert (await me.get("home"))["practice"] is None
    await post("answer", attempt_id=given, option="a")
    await post("answer", attempt_id=given, option="b")
    await post("hint", attempt_id=given, level=1)
    await post("answer", attempt_id=given, option="c")

    today = (await me.get("home"))["practice"]["days"]["points"][-1]
    assert (*counts(today), today["solved_later"]) == (0, 0, 0, 1, 1)
    # The one question there is was solved just now, so there is none to give.
    [lesson] = (await me.get("practice"))["most_wrong"]
    assert (lesson["first_page"], lesson["can_practise"]) == (10, False)
    await bank.Sets(tmp_path / "sets").load(me.db, [bank.question(1), bank.question(2)], name="more")
    assert (await me.get("practice"))["most_wrong"][0]["can_practise"] is True


# --- tasks --------------------------------------------------------------------------------------------------------


async def test_the_tasks_of_today_and_of_the_seven_days(me: Me):
    await me.planned(TODAY, 30, start_minute=16 * 60)
    await me.planned(TODAY, 45, done=True, start_minute=15 * 60)
    await me.planned(TODAY - timedelta(days=6), 60)
    await me.planned(TODAY - timedelta(days=7), 60)
    await me.planned(TODAY + timedelta(days=1), 20)
    await me.planned(TODAY, removed_at=at(0))

    home = await me.get("home")
    assert [(one["start_minute"], one["state"], one["lesson"]["lesson_name"]) for one in home["today_tasks"]] == [
        (900, "done", "درس 1"),
        (960, "planned", "درس 1"),
    ]
    tasks = home["tasks"]
    assert (tasks["planned"], tasks["done"], tasks["planned_minutes"], tasks["done_minutes"]) == (3, 1, 135, 45)
    assert [(one["day"], one["planned"], one["done"]) for one in tasks["days"]][:: len(tasks["days"]) - 1] == [
        ("2026-12-23", 1, 0),
        ("2026-12-29", 2, 1),
    ]

    # The week of «خطتي», from Sunday, with what is still to come.
    week = await me.get("tasks", first="2026-12-27", last="2027-01-02")
    assert [len(one["tasks"]) for one in week["days"]] == [0, 0, 2, 1, 0, 0, 0]
    assert (week["planned"], week["days"][2]["tasks"]) == (3, home["today_tasks"])


# --- books --------------------------------------------------------------------------------------------------------


async def test_where_the_student_stopped(me: Me):
    await me.stopped(TALES, 6, at(2))
    await me.stopped(SUMS, 10, at(0, 11), activity=f"{SUMS}/p010/q1")

    home = await me.get("home")
    stopped = home["stopped"]
    assert (stopped["book_id"], stopped["subject"], stopped["page_count"], stopped["view"]) == (SUMS, "جمع", 40, "sheet")
    assert (stopped["place"]["page"], stopped["place"]["printed_page_number"], stopped["place"]["share"]) == (10, "8", 0.25)
    assert stopped["lesson"]["lesson_name"] == "درس 1"
    assert stopped["activity"] == {"activity_id": f"{SUMS}/p010/q1", "kind": "question", "label": None, "number": "7"}
    assert [(one["book_id"], one["place"] and one["place"]["page"]) for one in home["books"]] == [
        (SUMS, 10),
        (TALES, 6),
        (SUMS_WORK, None),
    ]


async def test_the_books_of_the_grade_in_one_answer(me: Me, shelf: Shelf):  # noqa: F811
    await me.wrote(f"{SUMS}/p004/q1")
    await me.wrote(f"{SUMS}/p005/ex1")  # A solved example is no question.
    await me.wrote(f"{SUMS}/p006/q1", EMPTY_SHEET)
    await me.wrote(f"{SUMS_WORK}/p003/q1")
    await me.stopped(SUMS, 10, at(0))
    (shelf.storage / "covers").mkdir()
    (shelf.storage / "covers" / f"{SUMS}.webp").write_bytes(b"synthetic")

    books = (await me.get("books"))["books"]
    assert [(one["book_id"], one["kind"], one["page_count"], one["questions"], one["written"]) for one in books] == [
        (SUMS, "student_book", 40, 22, 1),
        (SUMS_WORK, "workbook", 40, 2, 1),
        (TALES, "student_book", 40, 8, 0),
    ]
    assert [one["place"] and one["place"]["share"] for one in books] == [0.25, None, None]
    assert [one["cover_url"] for one in books] == [f"/api/v1/library/books/{SUMS}/cover", None, None]

    # What was counted is counted again when the book is loaded anew.
    page = await me.db.get_one(BookPage, (SUMS, 4))
    page.record = {**page.record, "elements": [one for one in page.record["elements"] if one["type"] != "question"]}
    page.record_hash = "b" * 64
    await me.db.commit()
    assert [one["questions"] for one in (await me.get("books"))["books"]] == [21, 2, 8]


async def test_books_of_another_grade_are_not_on_the_shelf(me: Me, a_session_per_request: AsyncClient):
    student = await me.db.get_one(Student, me.id)
    student.grade = 12
    await me.db.commit()
    assert (await me.get("books"))["books"] == []

    # One the student opened before stays on the home.
    await me.stopped(SUMS, 10, at(0))
    assert [one["book_id"] for one in (await me.get("home"))["books"]] == [SUMS]


async def test_a_book_lesson_by_lesson(me: Me):
    lessons = [(one["lesson_name"], one["state"]) for one in (await me.get(f"books/{SUMS}"))["lessons"]]
    assert lessons == [("درس 1", "not_started"), ("درس 2", "not_started"), ("درس 3", "not_started")]

    await me.wrote(f"{SUMS}/p004/q1")
    await me.opened(f"{SUMS}/p004/q1", "hint_1")
    await me.opened(f"{SUMS}/p004/q1", "hint_2")
    await me.opened(f"{SUMS}/p005/q1", "solution")
    for page in range(13, 17):
        await me.wrote(f"{SUMS}/p{page:03d}/q1")
        await me.wrote(f"{SUMS}/p{page:03d}/ex1")
    found = await me.get(f"books/{SUMS}")
    assert [
        (
            one["printed_page_number"],
            one["last_page"],
            one["state"],
            one["questions"],
            one["written"],
            one["hints"],
            one["solutions"],
        )
        for one in found["lessons"]
    ] == [("2", 12, "in_progress", 9, 1, 1, 1), ("11", 16, "done", 4, 4, 0, 0), ("15", 25, "not_started", 9, 0, 0, 0)]
    assert (found["questions"], found["written"], found["cover_url"]) == (22, 5, None)

    assert said(await me.ask("books/NONE")) == (404, "book_not_found")


@pytest.mark.parametrize(
    ("what", "state"),
    [
        ("answer", "in_progress"),
        ("explanation", "in_progress"),
        ("hint", "in_progress"),
        ("place", "not_started"),
        ("task", "not_started"),
    ],
)
async def test_a_lesson_is_begun_by_work_in_it_and_not_by_a_visit_or_a_tick(me: Me, what: str, state: str):
    if what == "place":
        await me.stopped(SUMS, 14, at(0))
    elif what == "answer":
        await me.answered(at(0), right=False, lesson=13)
    elif what == "explanation":
        await me.put(
            ExplanationPosition(
                student_id=me.id,
                activity_id=f"{SUMS}/p014/ex1",
                explanation_version=1,
                position_ms=1,
                furthest_ms=1,
                step_index=0,
                client_sequence=1,
                saved_at=at(0),
            )
        )
    elif what == "hint":
        await me.opened(f"{SUMS}/p014/q1", "hint_1")
    else:
        await me.planned(TODAY, done=True, page=13, last_page=16, lesson_first_page=13)

    states = [one["state"] for one in (await me.get(f"books/{SUMS}"))["lessons"]]
    assert states == ["not_started", state, "not_started"]


# --- exams --------------------------------------------------------------------------------------------------------


async def test_the_exams_with_their_questions_by_lesson(me: Me, publish: Publish):  # noqa: F811
    first, second = {"book_id": SUMS, "first_page": 4}, {"book_id": SUMS, "first_page": 13}
    questions = [question(1, "a", lesson=second), question(2, "a", lesson=first), question(3, "a", lesson=second), question(4)]
    await publish(id="UNIT", lessons=[first, second], questions=questions)
    await publish(id="LESSON", kind="lesson", lesson=first, questions=[question(1), question(2)])

    for exam, chosen in (("UNIT", "aab"), ("LESSON", "b")):
        me.seat.time.pass_(minutes=1)
        await me.seat.start(exam)
        for number, option in enumerate(chosen, start=1):
            assert (await me.seat.choose(f"q{number}", option)).status_code == 200
        # Which lesson a question is from is not told while the exam runs.
        assert exam not in [one["exam_id"] for one in (await me.get("exams"))["exams"]]
        assert (await me.seat.submit()).status_code == 200

    found = await me.get("exams")
    lesson, unit = found["exams"]
    assert (lesson["exam_id"], unit["exam_id"], found["total"], found["has_more"]) == ("LESSON", "UNIT", 2, False)
    assert (unit["score"], unit["total_marks"], unit["correct"], unit["wrong"], unit["blank"]) == (2, 4, 2, 1, 1)
    assert [
        (one["lesson"] and one["lesson"]["first_page"], [(each["number"], each["outcome"]) for each in one["questions"]])
        for one in unit["lessons"]
    ] == [(13, [(1, "correct"), (3, "wrong")]), (4, [(2, "correct")]), (None, [(4, "blank")])]
    # An exam of one lesson names it once, for all its questions.
    [only] = lesson["lessons"]
    assert (only["lesson"]["lesson_name"], only["wrong"], only["blank"]) == ("درس 1", 1, 1)
    assert "SECRET" not in (await me.ask("exams")).text

    pages = [await me.get("exams", page=page, items_per_page=1) for page in (1, 2, 3)]
    assert [[one["exam_id"] for one in page["exams"]] for page in pages] == [["LESSON"], ["UNIT"], []]
    assert [page["has_more"] for page in pages] == [True, False, False]


async def test_the_home_shows_the_last_five_exams(me: Me, publish: Publish):  # noqa: F811
    for number in range(1, 7):
        await publish(id=f"E{number}", questions=[question(1)])
        me.seat.time.pass_(minutes=1)
        await me.seat.start(f"E{number}")
        await me.seat.choose("q1", "a")
        await me.seat.submit()
        if number == 5:
            assert (await me.get("home"))["more_exams"] is False

    home = await me.get("home")
    assert (len(home["exams"]), home["more_exams"]) == (5, True)
    assert (home["exams"][0]["score"], home["exams"][0]["total_marks"]) == (1, 1)
    times = [one["submitted_at"] for one in home["exams"]]
    assert times == sorted(times, reverse=True)


async def test_the_home_can_be_asked_for_twice_at_once(me: Me):
    await me.answered(at(0))
    answers = await asyncio.gather(*(me.ask("home") for _ in range(4)))
    assert {one.status_code for one in answers} == {200}
    assert len({one.text for one in answers}) == 1
