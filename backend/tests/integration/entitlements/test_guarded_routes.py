"""Every guarded study route, with the trial lesson and without, against docs/api-entitlements.md section 7."""

from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

import pytest
from httpx import Response
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from src.modules.s01_identity.consent.models import Consent
from src.modules.s04_entitlements.catalogue import FEATURES, Plan
from src.modules.s04_entitlements.models import Entitlement
from src.modules.s05_library.models import BookEdition
from src.modules.s08_practice.models import Sheet
from tests.integration.entitlements.helpers import consented, hold, said
from tests.integration.library.conftest import BOOK, Shelf, record, shelf  # noqa: F401
from tests.integration.practice.test_api import Student, position, sheet
from tests.integration.practice.test_lesson_flow import fill
from tests.integration.skeleton.test_students import register, sign_in

LIBRARY, PRACTICE = "/api/v1/library", "/api/v1/practice"
PAGES = f"{LIBRARY}/books/{BOOK}/pages"
TRIAL, OTHER = 10, 20
"""A page of the trial lesson, which runs from 10 to 12, and the one page of the next lesson."""

Call = Callable[[Student, int], Awaitable[Response]]


def activity(page: int, key: str = "q1") -> str:
    return f"{BOOK}/p{page:03d}/{key}"


def place(page: int) -> dict[str, Any]:
    return {"book_id": BOOK, "page": page, "activity_id": None, "view": None}


NEW_WORK: dict[str, Call] = {
    "page": lambda one, page: one.client.get(f"{PAGES}/{page}"),
    "image": lambda one, page: one.client.get(f"{PAGES}/{page}/image"),
    "explanation": lambda one, page: one.get(f"{LIBRARY}/explanation", activity(page, "ex1")),
    "position": lambda one, page: one.put(f"{PRACTICE}/explanation-position", position(1, activity_id=activity(page, "ex1"))),
    "new sheet": lambda one, page: one.post(f"{PRACTICE}/sheet/new", {"activity_id": activity(page)}),
    "hint": lambda one, page: one.post(f"{PRACTICE}/hints/open", {"activity_id": activity(page), "level": 1}),
    "solution": lambda one, page: one.post(f"{PRACTICE}/solutions/opened", {"activity_ids": [activity(page)]}),
    "place": lambda one, page: one.put(f"{PRACTICE}/book-place", place(page)),
}
SAVE: dict[str, Call] = {"sheet": lambda one, page: one.put(f"{PRACTICE}/sheet", sheet(0, "x", activity_id=activity(page)))}
OWN_WORK: dict[str, Call] = {
    "my position": lambda one, page: one.get(f"{PRACTICE}/explanation-position", activity(page, "ex1")),
    "my sheet": lambda one, page: one.get(f"{PRACTICE}/sheet", activity(page)),
    "my archived sheets": lambda one, page: one.get(f"{PRACTICE}/sheet/archived", activity(page)),
    "my hints": lambda one, page: one.get(f"{PRACTICE}/hints", activity(page)),
    "lesson parts": lambda one, page: one.client.get(f"{LIBRARY}/books/{BOOK}/lessons/{page}"),
    "my lesson": lambda one, page: one.client.get(f"{PRACTICE}/lesson-work", params={"book": BOOK, "first_page": page}),
}
GUARDED = NEW_WORK | SAVE | OWN_WORK
OPEN = [
    f"{LIBRARY}/books",
    f"{LIBRARY}/books/{BOOK}/lessons",
    PAGES,
    f"{PRACTICE}/book-places",
    "/api/v1/entitlements/me",
    "/api/v1/entitlements/plans",
    "/api/v1/students/me",
    "/api/v1/students/me/devices",
    "/api/v1/students/me/consent",
]

pytestmark = pytest.mark.usefixtures("fresh_login_lockout")


@pytest.fixture
async def student(client: Any, shelf: Shelf, db_session: AsyncSession) -> Student:  # noqa: F811
    """A new student, with neither consent nor a plan. The lesson of pages 10 to 12 is the trial."""
    after = record(OTHER, last=OTHER)
    after["sections"][1] |= {"number": "3", "name": "درس آخر", "starts_on_page": OTHER}
    shelf.put(OTHER, after)
    await fill(shelf, db_session)
    await db_session.execute(update(BookEdition).where(BookEdition.id == BOOK).values(trial_first_page=10, trial_last_page=12))
    await db_session.commit()
    registered = await register(client)
    student = Student(client, await sign_in(client))
    student.id = registered.json()["id"]  # type: ignore[attr-defined]

    return student


def id_of(student: Student) -> UUID:
    return UUID(student.id)  # type: ignore[attr-defined]


async def codes(student: Student, page: int, calls: dict[str, Call] = GUARDED) -> dict[str, Any]:
    """The refusal of each route, or ``None`` where the guard let the request through."""
    answers = {name: await call(student, page) for name, call in calls.items()}

    return {name: said(answer)[1] if answer.status_code == 403 else None for name, answer in answers.items()}


def all_of(code: str | None, calls: dict[str, Call] = GUARDED) -> dict[str, str | None]:
    return dict.fromkeys(calls, code)


async def test_a_new_student_has_the_trial_lesson_from_end_to_end(student: Student):
    for name, call in GUARDED.items():
        answer = await call(student, TRIAL)
        assert answer.status_code == 200, (name, answer.text)


async def test_beyond_the_trial_lesson_consent_comes_first_and_then_a_plan(student: Student, db_session: AsyncSession):
    assert await codes(student, OTHER) == all_of("consent_required")

    await consented(db_session, id_of(student))
    assert await codes(student, OTHER) == all_of("subscription_required")

    await hold(db_session, id_of(student), Plan.BASIC)
    assert await codes(student, OTHER) == all_of(None)


async def test_a_plan_opens_nothing_without_consent_nor_once_it_is_withdrawn(student: Student, db_session: AsyncSession):
    await hold(db_session, id_of(student), Plan.PRO)
    assert await codes(student, OTHER) == all_of("consent_required")

    await consented(db_session, id_of(student))
    assert await codes(student, OTHER) == all_of(None)

    await student.post("/api/v1/students/me/consent/withdraw", None)
    assert await codes(student, OTHER) == all_of("consent_required")
    assert await codes(student, TRIAL) == all_of(None)


async def test_what_a_student_needs_without_a_plan_is_never_locked(student: Student):
    assert {path: (await student.client.get(path)).status_code for path in OPEN} == dict.fromkeys(OPEN, 200)
    assert (await student.post("/api/v1/students/me/consent/link", None)).status_code == 201
    books = (await student.client.get(f"{LIBRARY}/books")).json()["books"]
    assert {book["id"]: book["trial_lesson"] for book in books} == {
        BOOK: {"first_page": 10, "last_page": 12},
        "TEST_WB1": None,
    }


async def test_the_refusal_names_the_feature_of_each_route(student: Student):
    named = {name: (await call(student, OTHER)).json()["feature"] for name, call in GUARDED.items()}

    assert named == {
        "page": "book.full_page",
        "image": "book.full_page",
        "explanation": "video.recorded",
        "position": "video.board_sync",
        "new sheet": "mathlab.sheet",
        "hint": "practice.hints",
        "solution": "mathlab.approved_answer",
        "place": "book.saved_place",
        "sheet": "mathlab.sheet",
        "my position": "video.board_sync",
        "my sheet": "mathlab.draft",
        "my archived sheets": "mathlab.draft",
        "my hints": "practice.hints",
        "lesson parts": "book.lesson_end",
        "my lesson": "book.lesson_end",
    }
    assert {FEATURES[key].plan for key in named.values()} == {Plan.BASIC}


async def test_correcting_a_sheet_needs_plus(student: Student, db_session: AsyncSession):
    """D105, D251: the one guarded route of the sheet that Basic does not open, nor the trial lesson that comes with it."""
    asked = {"activity_id": activity(OTHER), "revision": 1}
    correct = f"{PRACTICE}/sheet/correction"
    assert said(await student.post(correct, {**asked, "activity_id": activity(TRIAL)})) == (403, "consent_required")

    await consented(db_session, id_of(student))
    await hold(db_session, id_of(student), Plan.BASIC)
    refused = await student.post(correct, asked)
    assert said(refused) == (403, "feature_not_in_plan")
    assert refused.json()["feature"] == "mathlab.review_steps"


async def end_plan(db: AsyncSession, student: Student, *, days_ago: float) -> None:
    await db.execute(
        update(Entitlement)
        .where(Entitlement.student_id == id_of(student))
        .values(starts_at=datetime.now(UTC) - timedelta(days=60), ends_at=datetime.now(UTC) - timedelta(days=days_ago))
    )
    await db.commit()


async def test_when_a_plan_ends_the_work_is_kept_and_nothing_new_starts(student: Student, db_session: AsyncSession):
    """D196, and the last save of a sheet that is open on the screen."""
    await consented(db_session, id_of(student))
    await hold(db_session, id_of(student), Plan.BASIC)
    begun = sheet(0, "mine", activity_id=activity(OTHER))
    await student.put(f"{PRACTICE}/sheet", begun)
    refused = (await student.put(f"{PRACTICE}/sheet", {**begun, "typed": ["late"]})).json()["rejected_copy_id"]
    copy = f"{PRACTICE}/sheet/rejected-copies/{refused}"

    await end_plan(db_session, student, days_ago=40)

    assert await codes(student, OTHER, NEW_WORK) == all_of("subscription_required", NEW_WORK)
    assert await codes(student, OTHER, OWN_WORK) == all_of(None, OWN_WORK)
    assert (await student.client.get(copy)).json()["typed"] == ["late"]
    # The sheet that was begun is saved however late. One never saved is new work, but for the day after the end.
    assert (await student.put(f"{PRACTICE}/sheet", {**begun, "base_revision": 1})).json()["revision"] == 2
    unsaved = sheet(0, "x", activity_id=activity(OTHER, "ex1"))
    assert said(await student.put(f"{PRACTICE}/sheet", unsaved)) == (403, "subscription_required")
    await end_plan(db_session, student, days_ago=0.1)
    assert (await student.put(f"{PRACTICE}/sheet", unsaved)).status_code == 200


async def test_after_a_withdrawal_nothing_more_is_saved(student: Student, db_session: AsyncSession):
    await consented(db_session, id_of(student))
    await hold(db_session, id_of(student), Plan.BASIC)
    begun = sheet(0, "mine", activity_id=activity(OTHER))
    await student.put(f"{PRACTICE}/sheet", begun)
    await db_session.execute(update(Consent).values(withdrawn_at=datetime.now(UTC), withdrawn_by="guardian"))
    await db_session.commit()

    later = await student.put(f"{PRACTICE}/sheet", {**begun, "base_revision": 1, "typed": ["more"]})

    assert said(later) == (403, "consent_required")
    typed = await db_session.scalar(select(Sheet.content["typed"]))
    assert typed == ["mine"]


async def test_a_plan_that_never_began_leaves_nothing_open(student: Student, db_session: AsyncSession):
    await consented(db_session, id_of(student))
    waiting = await hold(db_session, id_of(student), Plan.PRO, starts=5)
    assert await codes(student, OTHER, OWN_WORK) == all_of("subscription_required", OWN_WORK)

    waiting.revoked_at, waiting.revoked_by, waiting.revoke_reason = datetime.now(UTC), 0, "test"
    await db_session.commit()
    assert await codes(student, OTHER, OWN_WORK) == all_of("subscription_required", OWN_WORK)


async def test_an_archived_sheet_comes_back_only_where_the_activity_is_open(student: Student, db_session: AsyncSession):
    await consented(db_session, id_of(student))
    await hold(db_session, id_of(student), Plan.BASIC)
    put_away = {}
    for page in (TRIAL, OTHER):
        await student.put(f"{PRACTICE}/sheet", sheet(0, "x", activity_id=activity(page)))
        new = await student.post(f"{PRACTICE}/sheet/new", {"activity_id": activity(page)})
        put_away[page] = {"archived_sheet_id": new.json()["archived_sheet_id"]}
    await end_plan(db_session, student, days_ago=0.1)

    restore = f"{PRACTICE}/sheet/restore"
    assert (await student.post(restore, put_away[TRIAL])).status_code == 200
    assert said(await student.post(restore, put_away[OTHER])) == (403, "subscription_required")
    assert said(await student.post(restore, {"archived_sheet_id": str(uuid4())})) == (404, "no_archived_sheet")


async def test_solutions_of_the_trial_lesson_do_not_carry_others_with_them(student: Student):
    both = {"activity_ids": [activity(TRIAL), activity(OTHER)]}

    assert said(await student.post(f"{PRACTICE}/solutions/opened", both)) == (403, "consent_required")


async def test_a_page_nobody_can_open_is_missing_and_not_locked(student: Student):
    assert said(await student.client.get(f"{PAGES}/30")) == (404, "page_not_prepared")
    assert said(await student.client.get(f"{LIBRARY}/books/NOPE/pages/10")) == (404, "book_not_found")
    assert said(await student.put(f"{PRACTICE}/book-place", place(30))) == (404, "page_not_prepared")
