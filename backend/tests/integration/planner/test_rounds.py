"""«أنشئ خطتي» over HTTP: the preview, applying it, and taking it back. The contract is docs/api-planner.md."""

import json
from collections import Counter
from uuid import uuid4

import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.modules.s11_progress.ledger import LEDGER
from src.modules.s11_progress.planner.models import PlanRound, PlanSetting, PlanTask
from tests.integration.entitlements.helpers import events, said
from tests.integration.exams.helpers import Time
from tests.integration.planner.conftest import SUMS, SUMS_WORK, TALES, Planner, hours

TODAY, TOMORROW = "2026-12-29", "2026-12-30"
FOUR = 16 * 60


def places(preview: dict, subject: str = "جمع") -> list[tuple[str, int, int]]:
    return [(one["book_id"], one["page"], one["last_page"]) for one in preview["sessions"] if one["subject"] == subject]


async def test_the_setup_knows_the_subjects_and_asks_for_nothing_it_knows(plus: Planner):
    setup = (await plus.client.get("/api/v1/plan/setup")).json()

    assert (setup["version"], setup["settings"]["free"], setup["today"]) == (0, [], TODAY)
    sums, tales = setup["subjects"]
    assert (sums["subject"], tales["subject"]) == ("جمع", "حكايات")
    # The workbook's lesson stands behind the same lesson of the student's book.
    assert [(one["book_id"], one["first_page"]) for one in sums["lessons"]] == [
        (SUMS, 4),
        (SUMS_WORK, 3),
        (SUMS, 13),
        (SUMS_WORK, 4),
        (SUMS, 17),
    ]
    assert (sums["begins_at"], tales["begins_at"]) == (0, 0)


async def test_a_plan_follows_the_books_and_the_hours_the_student_gave(plus: Planner):
    preview = await plus.preview()

    assert (preview["first_day"], preview["last_day"]) == (TODAY, "2027-01-09")
    # Nine pages are two sessions of 45 minutes at 10 minutes a page. One page of the workbook is one.
    assert places(preview) == [
        (SUMS, 4, 7),
        (SUMS, 8, 12),
        (SUMS_WORK, 3, 3),
        (SUMS, 13, 16),
        (SUMS_WORK, 4, 4),
        (SUMS, 17, 20),
        (SUMS, 21, 25),
    ]
    assert places(preview, "حكايات") == [(TALES, 5, 8), (TALES, 9, 12)]
    assert [one["subject"] for one in preview["sessions"][:4]] == ["جمع", "حكايات"] * 2
    assert {(one["start_minute"], one["minutes"]) for one in preview["sessions"]} == {(FOUR, 45), (FOUR + 60, 45)}
    assert max(Counter(one["day"] for one in preview["sessions"]).values()) == 2
    assert {one["reason"] for one in preview["sessions"]} == {"next_in_book"}
    sums, tales = preview["subjects"]
    # A lesson and its page of the workbook are one lesson.
    assert (sums["lessons_finished"], sums["lessons_after"], sums["finished_on"]) == (3, 0, "2027-01-02")
    assert (tales["lessons_finished"], tales["finished_on"], tales["exam_on"]) == (2, TOMORROW, None)


async def test_a_preview_is_the_same_each_time_and_changes_nothing(plus: Planner, db_session: AsyncSession):
    first = await plus.preview()
    await plus.preview(daily_limit_minutes=60)
    assert await plus.preview() == first
    for table in (PlanTask, PlanRound, PlanSetting):
        assert await db_session.scalar(select(func.count()).select_from(table)) == 0
    assert (await plus.week())["empty"] is True


async def test_less_time_a_day_shows_what_it_costs(plus: Planner):
    hour = await plus.preview(daily_limit_minutes=60, free=hours()["free"][3:5])
    # Wednesday and Thursday twice, one session a day: four sessions, and the rest is said.
    assert [one["day"] for one in hour["sessions"]] == [TOMORROW, "2026-12-31", "2027-01-06", "2027-01-07"]
    sums, tales = hour["subjects"]
    assert (sums["lessons_finished"], sums["lessons_after"]) == (0, 3)
    assert (tales["lessons_finished"], tales["lessons_after"]) == (2, 0)
    assert sums["finished_on"] > "2027-01-09"
    nothing = await plus.preview(free=[])
    assert (nothing["sessions"], nothing["subjects"][0]["finished_on"]) == ([], None)


async def test_an_exam_comes_first_and_what_will_not_be_ready_is_said(plus: Planner):
    exams = [{"subject": "حكايات", "day": "2026-12-31"}]
    preview = await plus.preview(exams=exams, daily_limit_minutes=45)

    assert [(one["day"], one["subject"], one["reason"]) for one in preview["sessions"][:3]] == [
        (TODAY, "حكايات", "exam_near"),
        (TOMORROW, "حكايات", "exam_near"),
        ("2026-12-31", "جمع", "next_in_book"),
    ]
    assert preview["subjects"][1] | {"lessons_after_exam": 0, "exam_on": "2026-12-31"} == preview["subjects"][1]
    soon = await plus.preview(exams=[{"subject": "جمع", "day": TOMORROW}])
    assert soon["subjects"][0]["lessons_after_exam"] == 3


async def test_the_student_chooses_the_subjects_and_where_each_begins(plus: Planner):
    preview = await plus.preview(
        subjects=[{"subject": "جمع", "book_id": SUMS, "first_page": 13}, {"subject": "حكايات", "included": False}]
    )
    assert places(preview)[0] == (SUMS, 13, 16)
    assert [one["subject"] for one in preview["subjects"]] == ["جمع"]
    for wrong in (
        {"subjects": [{"subject": "كيمياء"}]},
        {"subjects": [{"subject": "جمع", "book_id": SUMS, "first_page": 5}]},
        {"exams": [{"subject": "كيمياء", "day": TOMORROW}]},
    ):
        assert said(await plus.send("POST", "/preview", hours(**wrong))) == (422, "plan_unknown_choice")


async def test_it_begins_where_the_student_stopped_reading(plus: Planner):
    headers = {"X-CSRF-Token": plus.seat.csrf, "Idempotency-Key": str(uuid4())}
    place = {"book_id": SUMS, "page": 14, "activity_id": None, "view": None}
    assert (await plus.client.put("/api/v1/practice/book-place", json=place, headers=headers)).status_code == 200

    assert (await plus.client.get("/api/v1/plan/setup")).json()["subjects"][0]["begins_at"] == 2
    assert places(await plus.preview())[0] == (SUMS, 13, 16)


async def test_what_is_behind_the_student_is_not_planned_again(
    plus: Planner,
    publish,
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
):
    # An exam of the first lesson, and work on every activity of the first tale.
    await publish(kind="lesson", scope="الدرس 1", lesson={"book_id": SUMS, "first_page": 4})
    await plus.seat.start()
    await plus.seat.submit()
    headers = {"X-CSRF-Token": plus.seat.csrf}
    lesson = {"book": TALES, "first_page": 5}
    work = (await plus.client.get("/api/v1/practice/lesson-work", params=lesson)).json()["activities"]
    assert work

    async def write(activities: list[dict]) -> None:
        for one in activities:
            sheet = {"activity_id": one["activity_id"], "base_revision": 0, "strokes": [], "typed": ["4"]}
            answer = await plus.client.put(
                "/api/v1/practice/sheet", json=sheet, headers={**headers, "Idempotency-Key": str(uuid4())}
            )
            assert answer.status_code == 200, answer.text

    setup = (await plus.client.get("/api/v1/plan/setup")).json()
    assert [one["behind"] for one in setup["subjects"][0]["lessons"]] == [True, False, False, False, False]

    await write(work[1:])
    assert places(await plus.preview(), "حكايات")[0] == (TALES, 5, 8)
    await write(work[:1])
    preview = await plus.preview()
    assert places(preview, "حكايات") == [(TALES, 9, 12)]
    assert places(preview)[0] == (SUMS_WORK, 3, 3)


async def test_applying_saves_the_plan_that_was_seen(plus: Planner, db_session: AsyncSession):
    preview = await plus.preview()
    operation = uuid4()
    applied = await plus.apply(operation=operation, seen=preview["fingerprint"])
    assert applied.status_code == 200, applied.text
    said_ = applied.json()
    assert (said_["added"], said_["replaced"], said_["settings_version"]) == (9, 0, 1)

    week = await plus.week(TODAY, "2027-01-09")
    asked = ("day", "start_minute", "minutes", "subject", "book_id", "page", "last_page", "reason")
    assert [{name: one[name] for name in asked} for one in week["tasks"]] == [
        {name: one[name] for name in asked} for one in preview["sessions"]
    ]
    assert {(one["origin"], one["state"], one["pinned"]) for one in week["tasks"]} == {("planner", "planned", False)}
    assert (week["last_plan"], week["daily_limit_minutes"]) == (said_["id"], 120)

    again = await plus.apply(operation=operation, seen=preview["fingerprint"])
    assert again.json() == said_
    assert len((await plus.week(TODAY, "2027-01-09"))["tasks"]) == 9
    assert [kind for kind, _, _ in await events(db_session, LEDGER)] == ["PlanSettingsSaved", "PlanApplied"]


async def test_what_changed_since_the_preview_is_shown_again_first(plus: Planner, time: Time):
    seen = (await plus.preview())["fingerprint"]
    await plus.added(TODAY, FOUR)
    stale = await plus.apply(seen=seen)
    assert said(stale) == (409, "plan_preview_stale")
    assert (await plus.week())["last_plan"] is None

    seen = (await plus.preview())["fingerprint"]
    time.pass_(minutes=30)  # Nothing changes for an hour that is still to come.
    assert (await plus.apply(seen=seen)).status_code == 200
    assert said(await plus.apply(version=0)) == (409, "plan_settings_changed")


async def test_a_plan_without_a_session_is_not_saved(plus: Planner):
    assert said(await plus.apply(free=[])) == (422, "plan_empty")
    assert (await plus.client.get("/api/v1/plan/setup")).json()["version"] == 0


async def test_a_second_plan_leaves_the_students_own_the_pinned_and_the_done(plus: Planner):
    own = await plus.added(TODAY, FOUR, book_id=TALES, page=6)
    await plus.apply()
    tasks = {(one["book_id"], one["page"]): one for one in (await plus.week(TODAY, "2027-01-09"))["tasks"]}
    done = (await plus.on(tasks[SUMS, 4], "done", done=True)).json()
    pinned = (await plus.change(tasks[SUMS, 8], pinned=True)).json()
    begun = (await plus.send("POST", f"/tasks/{tasks[SUMS_WORK, 3]['id']}/start")).json()

    preview = await plus.preview(daily_limit_minutes=180)
    assert (preview["replaced"], preview["kept"]) == (len(tasks) - 4, 3)
    # No page is planned twice: neither what is done nor what stays.
    covered = {(one["book_id"], one["page"]) for one in preview["sessions"]}
    assert not covered & {(SUMS, 4), (SUMS, 8), (SUMS_WORK, 3), (TALES, 6)}
    assert places(preview, "حكايات")[0] == (TALES, 5, 8)
    assert (await plus.apply(version=1, daily_limit_minutes=180)).status_code == 200

    after = (await plus.week(TODAY, "2027-01-09"))["tasks"]
    assert {one["id"] for one in after} >= {own["id"], done["id"], pinned["id"], begun["id"]}
    times = sorted((one["day"], one["start_minute"], one["minutes"]) for one in after)
    for (day, start, minutes), (next_day, next_start, _) in zip(times, times[1:], strict=False):
        assert day != next_day or start + minutes <= next_start


async def test_missed_sessions_are_shared_out_again_and_not_heaped_on_tomorrow(plus: Planner, time: Time):
    await plus.apply()
    time.pass_(minutes=3 * 24 * 60)
    today = "2027-01-01"
    missed = [one for one in (await plus.week(TODAY, "2027-01-09"))["tasks"] if one["state"] == "missed"]
    assert len(missed) == 6

    preview = await plus.preview()
    assert (preview["sessions"][0]["day"], places(preview)[0]) == (today, (SUMS, 4, 7))
    assert max(Counter(one["day"] for one in preview["sessions"]).values()) == 2
    await plus.apply(version=1)
    week = await plus.week(TODAY, "2027-01-09")
    assert ([one for one in week["tasks"] if one["state"] == "missed"], week["waiting"]) == ([], [])


async def test_taking_a_plan_back_brings_the_one_before(plus: Planner, db_session: AsyncSession):
    await plus.apply()
    before = [(one["id"], one["day"], one["start_minute"]) for one in (await plus.week(TODAY, "2027-01-09"))["tasks"]]
    await plus.apply(version=1, daily_limit_minutes=60)
    between = (await plus.week(TODAY, "2027-01-09"))["tasks"]
    assert not {one["id"] for one in between} & {one[0] for one in before}
    begun = (await plus.send("POST", f"/tasks/{between[0]['id']}/start")).json()

    operation = uuid4()
    undone = await plus.send("POST", "/undo", operation=operation)
    assert undone.json() | {"removed": len(between) - 1, "brought_back": len(before)} == undone.json()
    assert (await plus.send("POST", "/undo", operation=operation)).json() == undone.json()

    after = {one["id"]: one for one in (await plus.week(TODAY, "2027-01-09"))["tasks"]}
    # What the student began stays, and the one that stood at its hour comes back without an hour.
    assert after.keys() == {one[0] for one in before} | {begun["id"]}
    for task_id, day, start in before:
        hour = None if (day, start) == (begun["day"], begun["start_minute"]) else start
        assert (after[task_id]["day"], after[task_id]["start_minute"]) == (day, hour)
    assert (await plus.week())["last_plan"] is None
    assert said(await plus.send("POST", "/undo")) == (409, "plan_nothing_to_undo")
    assert (await events(db_session, LEDGER))[-1][0] == "PlanUndone"


async def test_settings_are_saved_on_the_version_that_was_read(plus: Planner):
    assert (await plus.send("PUT", "/settings", {"version": 0, "settings": hours()})).json()["version"] == 1
    assert said(await plus.send("PUT", "/settings", {"version": 0, "settings": hours()})) == (409, "plan_settings_changed")
    saved = (await plus.client.get("/api/v1/plan/setup")).json()
    assert (saved["version"], saved["settings"]["free"]) == (1, hours()["free"])


@pytest.mark.parametrize(
    "wrong",
    [
        {"daily_limit_minutes": 50},
        {"daily_limit_minutes": 900},
        {"session_minutes": 0},
        {"free": [{"weekday": 7, "start_minute": 0, "end_minute": 60}]},
        {"free": [{"weekday": 1, "start_minute": 60, "end_minute": 60}]},
        {"free": [{"weekday": 1, "start_minute": 0, "end_minute": 60}, {"weekday": 1, "start_minute": 30, "end_minute": 90}]},
        {"protected": [{"label": "  ", "weekday": 1, "start_minute": 0, "end_minute": 60}]},
        {"protected": [{"label": "نوم", "start_minute": 0, "end_minute": 60}]},
        {"protected": [{"label": "نوم", "weekday": 1, "day": TODAY, "start_minute": 0, "end_minute": 60}]},
        {"subjects": [{"subject": "جمع"}, {"subject": "جمع"}]},
        {"subjects": [{"subject": "جمع", "book_id": SUMS}]},
    ],
)
async def test_times_that_make_no_sense_are_refused(plus: Planner, wrong: dict):
    assert (await plus.send("POST", "/preview", hours(**wrong))).status_code == 422, json.dumps(wrong)
