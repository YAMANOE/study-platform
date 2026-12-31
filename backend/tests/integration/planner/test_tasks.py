"""Tasks by hand over HTTP. The contract is docs/api-planner.md."""

import asyncio
from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest
from fastapi.routing import APIRoute
from httpx import AsyncClient
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from src.modules.common.events import dispatch_pending, record_event
from src.modules.s04_entitlements.catalogue import Plan
from src.modules.s04_entitlements.models import Entitlement
from src.modules.s08_practice.ledger import LEDGER as PRACTICE
from src.modules.s08_practice.models import BankAttempt
from src.modules.s11_progress import handlers
from src.modules.s11_progress.ledger import LEDGER
from src.modules.s11_progress.planner.models import PlanTask
from src.modules.s11_progress.planner.routes import router
from src.wiring.events import EVENT_HANDLERS, LEDGERS
from tests.integration.entitlements.helpers import consented, events, hold, said, subscribed
from tests.integration.exams.helpers import Time, seat
from tests.integration.planner.conftest import SUMS, SUMS_WORK, TALES, Planner, hours
from tests.integration.skeleton.test_students import register

TODAY, TOMORROW, YESTERDAY = "2026-12-29", "2026-12-30", "2026-12-28"
FOUR, FIVE = 16 * 60, 17 * 60


async def test_nothing_is_planned_until_something_is(plus: Planner):
    week = await plus.week()

    assert (week["empty"], week["tasks"], week["waiting"], week["last_plan"]) == (True, [], [], None)
    # Noon in Jordan, which is not noon in UTC.
    assert (week["today"], week["minute"], week["daily_limit_minutes"]) == (TODAY, 720, None)


async def test_a_task_by_hand_opens_a_lesson_a_page_or_a_question(plus: Planner):
    lesson = await plus.added(TODAY, FOUR, first_page=13)
    assert (lesson["subject"], lesson["book_kind"], lesson["origin"], lesson["reason"]) == (
        "جمع",
        "student_book",
        "student",
        None,
    )
    assert (lesson["page"], lesson["last_page"], lesson["printed_page_number"]) == (13, 16, "11")
    assert (lesson["lesson"]["lesson_name"], lesson["lesson"]["first_page"], lesson["activity_id"]) == ("درس 2", 13, None)
    assert (lesson["state"], lesson["pinned"], lesson["moved_from"], lesson["can_undo"]) == ("planned", False, None, False)

    page = await plus.added(TOMORROW, None, book_id=SUMS_WORK, page=4)
    assert (page["page"], page["last_page"], page["start_minute"], page["book_kind"]) == (4, 4, None, "workbook")
    question = await plus.added(book_id=TALES, activity_id=f"{TALES}/p006/q1")
    assert (question["page"], question["activity_id"], question["day"]) == (6, f"{TALES}/p006/q1", None)

    week = await plus.week()
    assert [one["id"] for one in week["tasks"]] == [lesson["id"], page["id"]]
    assert [one["id"] for one in week["waiting"]] == [question["id"]]
    assert (await plus.client.get(f"/api/v1/plan/tasks/{lesson['id']}")).json() == lesson


@pytest.mark.parametrize(
    ("place", "code"),
    [
        ({"book_id": "NONE", "first_page": 4}, "book_not_found"),
        ({"first_page": 5}, "lesson_not_found"),
        ({"page": 39}, "page_not_prepared"),
        ({"activity_id": f"{SUMS}/p004/none"}, "activity_not_found"),
        ({"activity_id": f"{TALES}/p006/q1"}, "activity_not_found"),
    ],
)
async def test_a_task_that_opens_nothing_is_refused(plus: Planner, place: dict, code: str):
    assert said(await plus.add(TODAY, FOUR, **place)) == (404, code)


@pytest.mark.parametrize(
    "body",
    [
        {"place": {"book_id": SUMS}},
        {"place": {"book_id": SUMS, "first_page": 4}, "start_minute": 960},
        {"place": {"book_id": SUMS, "first_page": 4}, "minutes": 7},
        {"place": {"book_id": SUMS, "first_page": 4}, "minutes": 300},
        {"place": {"book_id": SUMS, "first_page": 4}, "colour": "red"},
    ],
)
async def test_a_task_that_makes_no_sense_is_refused(plus: Planner, body: dict):
    assert (await plus.send("POST", "/tasks", body)).status_code == 422


async def test_an_hour_holds_one_thing(plus: Planner):
    first = await plus.added(TODAY, FOUR)
    taken = await plus.add(TODAY, FOUR + 40)
    assert said(taken) == (409, "plan_time_taken")
    assert (taken.json()["message"], taken.json()["task_id"]) == ("هذا الوقت فيه جمع حتى 16:45.", first["id"])

    # It may begin where the other ends, and a day may hold any number without an hour.
    other = await plus.added(TODAY, FOUR + 45)
    await plus.added(TODAY)
    await plus.added(TODAY)
    assert said(await plus.move(other, TODAY, FOUR + 30)) == (409, "plan_time_taken")
    assert said(await plus.change(first, minutes=50)) == (409, "plan_time_taken")


async def test_no_time_that_passed_nor_over_midnight_nor_years_ahead(plus: Planner):
    for day, start in ((YESTERDAY, None), (YESTERDAY, FOUR), (TODAY, 11 * 60 + 55)):
        past = await plus.add(day, start)
        assert said(past) == (422, "plan_time_past")
        assert past.json()["message"] == "هذا الوقت مضى. اختر وقتًا قادمًا."
    assert said(await plus.add(TODAY, 23 * 60 + 30)) == (422, "plan_over_midnight")
    assert said(await plus.add("2029-01-01")) == (422, "plan_too_far")
    assert (await plus.add(TODAY, 12 * 60)).status_code == 201


async def test_a_protected_time_is_taken_every_week_or_once(plus: Planner):
    lesson = {"label": " حصة خصوصية ", "subject": "جمع", "weekday": 3, "start_minute": FOUR, "end_minute": FOUR + 90}
    sport = {"label": "رياضة", "day": "2027-01-01", "start_minute": 600, "end_minute": 660}
    saved = await plus.send("PUT", "/settings", {"version": 0, "settings": hours(protected=[lesson, sport])})
    assert (saved.status_code, saved.json()["version"]) == (200, 1)

    for day in (TOMORROW, "2027-01-06"):
        refused = await plus.add(day, FIVE)
        assert said(refused) == (409, "plan_time_taken")
        assert refused.json()["message"] == "هذا الوقت فيه حصة خصوصية حتى 17:30."
    assert said(await plus.add("2027-01-01", 630)) == (409, "plan_time_taken")
    assert (await plus.add("2027-01-08", 630)).status_code == 201

    week = await plus.week()
    assert [(one["day"], one["label"], one["subject"]) for one in week["protected"]] == [
        (TOMORROW, "حصة خصوصية", "جمع"),
        ("2027-01-01", "رياضة", None),
    ]
    assert week["daily_limit_minutes"] == 120


async def test_moving_tells_where_it_was_and_is_taken_back_once(plus: Planner):
    task = await plus.added(TODAY, FOUR)
    moved = (await plus.move(task, "2027-01-02", FIVE)).json()
    assert (moved["day"], moved["start_minute"], moved["can_undo"]) == ("2027-01-02", FIVE, True)
    assert moved["moved_from"] == {"day": TODAY, "start_minute": FOUR}

    back = (await plus.on(moved, "undo")).json()
    assert {**back, "version": 1} == task
    assert back["version"] == 3
    nothing = await plus.on(back, "undo")
    assert said(nothing) == (409, "plan_nothing_to_undo")

    loose = (await plus.move(back, None, None)).json()
    assert (loose["day"], loose["start_minute"]) == (None, None)
    assert [one["id"] for one in (await plus.week())["waiting"]] == [task["id"]]


async def test_taking_back_is_refused_when_the_hour_was_given_away(plus: Planner):
    moved = (await plus.move(await plus.added(TODAY, FOUR), TOMORROW, FOUR)).json()
    await plus.added(TODAY, FOUR)

    assert said(await plus.on(moved, "undo")) == (409, "plan_time_taken")
    kept = (await plus.client.get(f"/api/v1/plan/tasks/{moved['id']}")).json()
    assert kept == moved


async def test_a_task_the_time_passed_over_is_missed_and_stays_in_sight(plus: Planner, time: Time):  # noqa: F811
    task = await plus.added(TODAY, 13 * 60)
    today = await plus.added(TODAY)
    time.pass_(minutes=60 + 44)
    assert [one["state"] for one in (await plus.week())["tasks"]] == ["planned", "planned"]
    time.pass_(minutes=1)
    assert [one["state"] for one in (await plus.week())["tasks"]] == ["missed", "planned"]

    # The next week still shows it: a missed task never just disappears (D233).
    time.pass_(minutes=7 * 24 * 60)
    later = await plus.week("2027-01-03", "2027-01-09")
    assert (later["tasks"], [one["id"] for one in later["waiting"]]) == ([], [task["id"], today["id"]])
    assert {one["state"] for one in later["waiting"]} == {"missed"}

    # It gets another hour, and its taking back returns it to the one that passed.
    moved = (await plus.move(later["waiting"][0], "2027-01-06", FOUR)).json()
    assert (moved["state"], moved["moved_from"]) == ("planned", {"day": TODAY, "start_minute": 780})
    assert (await plus.on(moved, "undo")).json()["state"] == "missed"


async def test_opening_a_task_begins_it_and_completes_nothing(plus: Planner, time: Time):  # noqa: F811
    task = await plus.added(TODAY, 13 * 60)
    begun = (await plus.send("POST", f"/tasks/{task['id']}/start")).json()
    assert (begun["state"], begun["done_by"]) == ("started", None)
    # Its hour ends while the student works. It is missed only when the day is over.
    time.pass_(minutes=180)
    again = (await plus.send("POST", f"/tasks/{task['id']}/start")).json()
    assert (again["state"], again["version"]) == ("started", begun["version"])
    time.pass_(minutes=24 * 60)
    assert (await plus.week())["tasks"][0]["state"] == "missed"


async def test_a_tick_is_the_students_word_and_can_be_taken_back(plus: Planner):
    task = await plus.added(TODAY, FOUR)
    done = (await plus.on(task, "done", done=True)).json()
    assert (done["state"], done["done_by"], done["can_undo"]) == ("done", "student", True)
    stays = await plus.move(done, TOMORROW, FOUR)
    assert said(stays) == (409, "plan_task_done")
    assert stays.json()["message"] == "هذه المهمة منجزة، وتبقى في مكانها."

    assert (await plus.on(done, "done", done=True)).json() == done
    assert (await plus.on(done, "undo")).json()["state"] == "planned"
    record = (await plus.client.get("/api/v1/progress/record")).json()
    assert record == {"subjects": []}


async def test_a_pin_needs_an_hour_and_leaves_with_it(plus: Planner):
    task = (await plus.change(await plus.added(TODAY, FOUR), pinned=True)).json()
    assert task["pinned"] is True
    # The pin is against the planner. The student moves what they like.
    moved = (await plus.move(task, TOMORROW, FOUR)).json()
    assert moved["pinned"] is True
    assert (await plus.move(moved, TOMORROW, None)).json()["pinned"] is False
    loose = await plus.added(TODAY)
    assert (await plus.change(loose, pinned=True)).json()["pinned"] is False


async def test_a_task_can_become_another_one(plus: Planner):
    task = await plus.added(TODAY, FOUR)
    changed = (await plus.change(task, place={"book_id": TALES, "first_page": 9}, minutes=60)).json()
    assert (changed["subject"], changed["page"], changed["minutes"], changed["start_minute"]) == ("حكايات", 9, 60, FOUR)
    assert (await plus.on(changed, "undo")).json()["subject"] == "جمع"


async def test_a_removed_task_is_gone_until_it_is_taken_back(plus: Planner):
    task = await plus.added(TODAY, FOUR)
    removed = (await plus.on(task, "remove")).json()
    assert removed == {"id": task["id"], "version": 2}
    week = await plus.week()
    assert (week["tasks"], week["empty"]) == ([], False)
    assert said(await plus.client.get(f"/api/v1/plan/tasks/{task['id']}")) == (404, "plan_task_not_found")
    assert said(await plus.on(removed, "remove")) == (404, "plan_task_not_found")
    assert (await plus.add(TODAY, FOUR)).status_code == 201
    assert said(await plus.on(removed, "undo")) == (409, "plan_time_taken")

    [other] = (await plus.week())["tasks"]
    await plus.on(other, "remove")
    assert (await plus.on(removed, "undo")).json()["id"] == task["id"]


async def test_a_change_made_on_an_older_task_is_refused(plus: Planner):
    task = await plus.added(TODAY, FOUR)
    moved = (await plus.move(task, TOMORROW, FOUR)).json()
    for answer in (
        await plus.move(task, TODAY, FIVE),
        await plus.on(task, "remove"),
        await plus.on(task, "undo"),
        await plus.on(task, "done", done=True),
    ):
        assert said(answer) == (409, "plan_task_changed")
        assert answer.json()["task"] == moved


async def test_an_operation_takes_effect_once(plus: Planner, db_session: AsyncSession):
    task = await plus.added(TODAY, FOUR)
    operation = uuid4()
    body = {"when": {"day": TOMORROW, "start_minute": FIVE}}
    first, second = [await plus.change(task, operation, **body) for _ in range(2)]
    assert first.json() == second.json()
    assert second.headers["Idempotency-Replayed"] == "true"
    assert said(await plus.change(task, operation, minutes=60)) == (409, "operation_id_conflict")
    assert [(kind, version) for kind, _, version in await events(db_session, LEDGER)] == [
        ("PlanTaskAdded", 1),
        ("PlanTaskChanged", 2),
    ]

    add = {"place": {"book_id": SUMS, "first_page": 4}, "day": TODAY, "start_minute": FOUR}
    same = uuid4()
    twice = await asyncio.gather(*(plus.send("POST", "/tasks", add, same) for _ in range(2)))
    assert twice[0].json() == twice[1].json()
    assert len((await plus.week())["tasks"]) == 2


async def test_of_two_that_want_one_hour_at_once_one_gets_it(plus: Planner):
    asked = await asyncio.gather(*(plus.add(TODAY, FOUR + 5 * index) for index in range(5)))
    assert sorted(one.status_code for one in asked) == [201, 409, 409, 409, 409]


async def test_a_refused_change_leaves_no_event(plus: Planner, db_session: AsyncSession):
    await plus.add(YESTERDAY)
    assert await events(db_session, LEDGER) == []


async def test_the_days_asked_for_are_bounded(plus: Planner):
    for first, last in (("2027-01-02", "2027-01-01"), ("2027-01-01", "2027-06-01")):
        answer = await plus.client.get("/api/v1/plan", params={"first": first, "last": last})
        assert said(answer) == (422, "plan_days")


async def test_another_student_sees_and_changes_nothing_of_it(
    plus: Planner,
    time: Time,  # noqa: F811
    db_session: AsyncSession,
    a_session_per_request: AsyncClient,
):
    task = await plus.added(TODAY, FOUR)
    await subscribed(a_session_per_request, db_session, "omar_11", Plan.PLUS)
    async with seat(time, "omar_11") as one:
        other = Planner(one)
        assert (await other.week())["empty"] is True
        assert said(await other.client.get(f"/api/v1/plan/tasks/{task['id']}")) == (404, "plan_task_not_found")
        for answer in (await other.move(task, TODAY, FIVE), await other.on(task, "remove"), await other.on(task, "undo")):
            assert said(answer) == (404, "plan_task_not_found")
        # And their hours are their own.
        assert (await other.add(TODAY, FOUR)).status_code == 201


# --- evidence -----------------------------------------------------------------------------------------------------


@pytest.fixture
def worker(sessions: async_sessionmaker[AsyncSession], monkeypatch: pytest.MonkeyPatch) -> async_sessionmaker[AsyncSession]:
    monkeypatch.setattr(handlers, "get_taskiq_session_factory", lambda: sessions)
    return sessions


async def test_a_handed_in_exam_of_the_lesson_completes_its_task(
    plus: Planner,
    publish,  # noqa: F811
    db_session: AsyncSession,
    worker: async_sessionmaker[AsyncSession],
):
    await publish(kind="lesson", scope="الدرس 1", lesson={"book_id": SUMS, "first_page": 4})
    lesson = await plus.added(TODAY, FOUR)
    question = await plus.added(TODAY, activity_id=f"{SUMS}/p004/q1")
    other = await plus.added(TODAY, first_page=13)
    later = await plus.added(TOMORROW, FOUR)

    await plus.seat.start()
    assert {one["state"] for one in (await plus.week())["tasks"]} == {"planned"}
    await plus.seat.submit()
    states = {one["id"]: (one["state"], one["done_by"]) for one in (await plus.week())["tasks"]}
    # Not what asks for one question, not another lesson, and not a session of a day to come.
    assert states == {
        lesson["id"]: ("done", "evidence"),
        question["id"]: ("planned", None),
        other["id"]: ("planned", None),
        later["id"]: ("planned", None),
    }
    # What an exam proved is not unticked.
    [done] = [one for one in (await plus.week())["tasks"] if one["id"] == lesson["id"]]
    assert (await plus.on(done, "done", done=False)).json()["state"] == "done"

    recorded = await events(db_session, LEDGER)
    for ledger in LEDGERS:
        assert (await dispatch_pending(worker, ledger, EVENT_HANDLERS)).failed == 0
    assert await events(db_session, LEDGER) == recorded
    assert [kind for kind, _, _ in recorded].count("PlanTaskDone") == 1


async def test_an_answered_question_of_the_lesson_begins_todays_task_and_no_more(
    plus: Planner,
    db_session: AsyncSession,
    worker: async_sessionmaker[AsyncSession],
    time: Time,  # noqa: F811
):
    today = await plus.added(TODAY, FOUR)
    later = await plus.added(TOMORROW, FOUR)
    other = await plus.added(TODAY, first_page=13)
    student = await db_session.scalar(select(PlanTask.student_id).limit(1))
    attempt = BankAttempt(
        student_id=student,
        question_id="Q1",
        question_version=1,
        activity_id=f"{SUMS}/p004/bank1",
        book_id=SUMS,
        lesson_first_page=4,
        asked_as="practice",
        given_at=time.now,
        touched_at=time.now,
        tries=1,
        first_option="a",
        first_correct=False,
        last_option="a",
    )
    db_session.add(attempt)
    await db_session.flush()
    await record_event(db_session, PRACTICE, "PracticeScored", record_id=attempt.id, record_version=1)
    await db_session.commit()

    for _ in range(2):
        for ledger in LEDGERS:
            assert (await dispatch_pending(worker, ledger, EVENT_HANDLERS)).failed == 0
    states = {one["id"]: (one["state"], one["done_by"]) for one in (await plus.week())["tasks"]}
    assert states == {today["id"]: ("started", None), later["id"]: ("planned", None), other["id"]: ("planned", None)}


# --- what a plan opens --------------------------------------------------------------------------------------------


async def test_basic_has_the_week_by_hand_and_not_the_planner(
    plus: Planner,
    time: Time,  # noqa: F811
    db_session: AsyncSession,
    a_session_per_request: AsyncClient,
):
    await subscribed(a_session_per_request, db_session, "basic_11", Plan.BASIC)
    async with seat(time, "basic_11") as one:
        basic = Planner(one)
        task = await basic.added(TODAY, FOUR)
        assert (await basic.move(task, TODAY, FIVE)).status_code == 200
        assert (await basic.client.get("/api/v1/plan/setup")).status_code == 200
        assert (await basic.send("PUT", "/settings", {"version": 0, "settings": hours()})).status_code == 200
        for path, body in (
            ("/preview", hours()),
            ("/apply", {"version": 1, "settings": hours(), "fingerprint": "0" * 64}),
            ("/undo", None),
        ):
            refused = await basic.send("POST", path, body)
            assert said(refused) == (403, "feature_not_in_plan")
            assert refused.json()["message"] == "هذه الميزة ليست ضمن باقتك. تبدأ من باقة Plus."
            assert refused.json()["feature"] == "plan.smart"


async def test_without_consent_or_a_plan_nothing_opens_and_after_one_the_week_stays_readable(
    plus: Planner,
    time: Time,  # noqa: F811
    db_session: AsyncSession,
    a_session_per_request: AsyncClient,
):
    student = (await register(a_session_per_request, "new_11")).json()["id"]
    async with seat(time, "new_11") as one:
        new = Planner(one)
        days = {"first": TODAY, "last": TODAY}
        assert said(await new.client.get("/api/v1/plan", params=days)) == (403, "consent_required")
        assert said(await new.add(TODAY)) == (403, "consent_required")
        await consented(db_session, student)
        assert said(await new.add(TODAY)) == (403, "subscription_required")
        await hold(db_session, student, Plan.PLUS)
        assert (await new.add(TODAY)).status_code == 201

        await db_session.execute(
            update(Entitlement).where(Entitlement.student_id == UUID(student)).values(ends_at=datetime.now(UTC))
        )
        await db_session.commit()
        assert len((await new.week())["tasks"]) == 1
        assert said(await new.add(TODAY)) == (403, "subscription_required")
        assert said(await new.send("POST", "/preview", hours())) == (403, "subscription_required")


async def test_every_change_needs_a_session_a_csrf_token_and_an_operation_id(plus: Planner, client: AsyncClient):
    for route in router.routes:
        assert isinstance(route, APIRoute)
        path = "/api/v1/plan" + route.path.replace("{task_id}", str(uuid4()))
        for method in route.methods:
            client.cookies.clear()
            assert (await client.request(method, path)).status_code in (401, 403), path
            if method in ("GET",) or route.path == "/preview":
                continue
            assert (await plus.client.request(method, path)).status_code == 403, path


async def test_tasks_of_a_student_are_bounded(plus: Planner, db_session: AsyncSession, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr("src.modules.s11_progress.planner.tasks.MAX_OPEN_TASKS", 2)
    first = await plus.added()
    await plus.added()
    assert said(await plus.add()) == (409, "plan_full")
    await plus.on(first, "done", done=True)
    assert (await plus.add()).status_code == 201
    assert await db_session.scalar(select(func.count()).select_from(PlanTask)) == 3
