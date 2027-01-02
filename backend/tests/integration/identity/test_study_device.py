"""One active study device (D160): taking the place, moving it, and what the other device can still do."""

import asyncio
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import uuid4

import pytest
from httpx import AsyncClient
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from src.infrastructure.auth.setup import auth
from src.modules.s01_identity.ledger import LEDGER
from src.modules.s01_identity.student.models import StudentDevice
from src.modules.s01_identity.study import access, service
from src.modules.s01_identity.study.constants import UNUSUAL_MOVES, StudyUse
from src.modules.s01_identity.study.exceptions import StudyConfirmationRequiredError
from src.modules.s01_identity.study.models import ActiveStudy, StudyMove
from src.modules.s08_practice.models import BookPlace, RejectedSheetCopy, Sheet
from tests.integration.entitlements.helpers import events, said, subscribed
from tests.integration.identity.helpers import DEVICES, ME, PHONE_AGENT, STUDY, Browser, signed_in
from tests.integration.library.conftest import BOOK, Shelf, shelf  # noqa: F401
from tests.integration.library.test_explanation import FIRST, SECOND
from tests.integration.practice.test_api import EXAMPLE, POSITION, SHEET, position, sheet
from tests.integration.skeleton.test_students import PASSWORD, register

PAGE = f"/api/v1/library/books/{BOOK}/pages/10"
EXPLANATION = "/api/v1/library/explanation"
PLACE = "/api/v1/practice/book-place"
HERE = {"book_id": BOOK, "page": 10, "activity_id": None, "view": None}

pytestmark = pytest.mark.usefixtures("fresh_login_lockout")


@pytest.fixture
async def book(shelf: Shelf, db_session: AsyncSession) -> None:  # noqa: F811
    shelf.put(10, FIRST)
    shelf.put(11, SECOND)
    await shelf.load(db_session)


@pytest.fixture
async def pair(client: AsyncClient, book: None, db_session: AsyncSession) -> tuple[Browser, Browser]:
    """A laptop that studies, and a phone that is signed in and registered."""
    await subscribed(client, db_session)
    laptop, phone = await signed_in(client), await signed_in(client, agent=PHONE_AGENT)
    assert (await laptop.put(SHEET, sheet(0, "one"))).status_code == 200
    assert (await phone.post(DEVICES, {"name": "هاتفي"})).status_code == 201

    return laptop, phone


async def count(db: AsyncSession, what: Any) -> int:
    return await db.scalar(select(func.count()).select_from(what)) or 0


async def test_signing_in_takes_no_place_and_studying_does(client: AsyncClient, book: None, db_session: AsyncSession):
    await subscribed(client, db_session)
    phone = await signed_in(client, agent=PHONE_AGENT)
    await phone.get(DEVICES)
    assert await phone.study() == {
        "active_device": None,
        "here": False,
        "registered": False,
        "version": 0,
        "password_needed": False,
        "password_reason": None,
    }

    assert (await phone.get(PAGE)).status_code == 200

    study = await phone.study()
    assert (study["here"], study["registered"], study["version"]) == (True, True, 1)
    assert study["active_device"]["name"] == "هاتف، Chrome Mobile"
    assert [kind for kind, _, _ in await events(db_session, LEDGER)][-2:] == ["DeviceRegistered", "StudyStarted"]


async def test_the_other_device_cannot_study_and_can_still_see_its_account_and_saved_work(pair: tuple[Browser, Browser]):
    laptop, phone = pair

    refused = [
        await phone.get(PAGE),
        await phone.get(EXPLANATION, activity=EXAMPLE),
        await phone.put(SHEET, sheet(1, "two")),
        await phone.post(f"{SHEET}/new", {"activity_id": EXAMPLE}),
        await phone.post(f"{SHEET}/restore", {"archived_sheet_id": str(uuid4())}),
        await phone.put(POSITION, position(1)),
        await phone.put(PLACE, HERE),
        await phone.post("/api/v1/practice/hints/open", {"activity_id": EXAMPLE, "level": 1}),
        await phone.post("/api/v1/practice/solutions/opened", {"activity_ids": [EXAMPLE]}),
    ]
    assert {said(answer) for answer in refused} == {(409, "study_on_another_device")}
    body = refused[0].json()
    assert body["message"].startswith("دراستك مفتوحة على جهاز آخر")
    assert (body["study"]["here"], body["study"]["version"]) == (False, 1)

    allowed = [
        await phone.get(ME),
        await phone.get(DEVICES),
        await phone.get("/api/v1/entitlements/me"),
        await phone.get("/api/v1/library/books"),
        await phone.get(f"/api/v1/library/books/{BOOK}/lessons"),
        await phone.get("/api/v1/practice/book-places"),
        await phone.get(SHEET, activity=EXAMPLE),
    ]
    assert [answer.status_code for answer in allowed] == [200] * len(allowed)
    assert allowed[-1].json()["typed"] == ["one"]
    assert (await laptop.put(SHEET, sheet(1, "two"))).status_code == 200


async def test_moving_study_keeps_the_work_and_stops_the_first_device(pair: tuple[Browser, Browser], db_session: AsyncSession):
    laptop, phone = pair

    moved = await phone.move_here()

    assert (moved.status_code, moved.json()["here"], moved.json()["version"]) == (200, True, 2)
    assert (await phone.get(SHEET, activity=EXAMPLE)).json()["typed"] == ["one"]
    assert (await phone.put(SHEET, sheet(1, "two"))).status_code == 200
    late = await laptop.put(SHEET, sheet(1, "late"))
    assert said(late) == (409, "study_on_another_device")
    assert late.json()["study"]["active_device"]["name"] == "هاتفي"
    assert (await laptop.study())["here"] is False
    assert (await db_session.scalars(select(StudyMove.confirmed))).all() == [False]
    assert ("StudyMoved", 1) in [(kind, version) for kind, _, version in await events(db_session, LEDGER)]


async def test_what_was_not_saved_before_the_move_is_not_lost(pair: tuple[Browser, Browser], db_session: AsyncSession):
    """The laptop's last lines were on their way. They stay on its screen, and D109's rule decides when it comes back."""
    laptop, phone = pair
    await phone.move_here()
    await phone.put(SHEET, sheet(1, "from the phone"))
    unsaved = sheet(1, "one", "not saved yet")
    assert said(await laptop.put(SHEET, unsaved)) == (409, "study_on_another_device")
    assert await count(db_session, RejectedSheetCopy) == 0

    await laptop.move_here()
    conflict = await laptop.put(SHEET, unsaved)

    assert said(conflict) == (409, "sheet_conflict")
    assert conflict.json()["sheet"]["typed"] == ["from the phone"]
    kept = await laptop.get(f"{SHEET}/rejected-copies/{conflict.json()['rejected_copy_id']}")
    assert kept.json()["typed"] == ["one", "not saved yet"]


async def test_what_was_not_saved_goes_on_when_nothing_was_written_meanwhile(pair: tuple[Browser, Browser]):
    laptop, phone = pair
    await phone.move_here()
    await laptop.move_here()

    assert (await laptop.put(SHEET, sheet(1, "one", "not saved yet"))).status_code == 200


async def test_an_old_position_that_arrives_after_the_move_changes_nothing(pair: tuple[Browser, Browser]):
    """D228: 08:10 from the device before, while 05:20 is the place."""
    laptop, phone = pair
    await laptop.put(POSITION, position(1, ms=320_000))
    await phone.move_here()

    assert said(await laptop.put(POSITION, position(2, ms=490_000))) == (409, "study_on_another_device")
    assert (await phone.get(POSITION, activity=EXAMPLE)).json()["position_ms"] == 320_000


async def test_a_repeated_move_gets_the_first_answer(pair: tuple[Browser, Browser], db_session: AsyncSession):
    laptop, phone = pair
    operation = uuid4()
    first = await phone.post(STUDY, {"version": 1}, operation)
    again = await phone.post(STUDY, {"version": 1}, operation)
    elsewhere = await laptop.post(STUDY, {"version": 1}, operation)

    assert (again.json(), again.headers["Idempotency-Replayed"]) == (first.json(), "true")
    assert said(elsewhere) == (409, "operation_id_conflict")
    assert await count(db_session, StudyMove) == 1


async def test_moving_to_the_device_that_studies_changes_nothing(pair: tuple[Browser, Browser], db_session: AsyncSession):
    laptop, _ = pair

    assert (await laptop.move_here(version=77)).json()["version"] == 1
    assert await count(db_session, StudyMove) == 0


async def test_of_two_devices_that_start_at_once_one_studies(
    a_session_per_request: AsyncClient, book: None, db_session: AsyncSession
):
    client = a_session_per_request
    await subscribed(client, db_session)
    browsers = [Browser(client) for _ in range(3)]
    for browser in browsers:
        await browser.sign_in()

    answers = await asyncio.gather(*(browser.put(PLACE, HERE) for browser in browsers))

    assert sorted(answer.status_code for answer in answers) == [200, 409, 409]
    assert {answer.json()["code"] for answer in answers if answer.status_code == 409} == {"study_on_another_device"}
    assert (await count(db_session, ActiveStudy), await count(db_session, StudentDevice)) == (1, 1)
    assert [(await browser.study())["here"] for browser in browsers] == [answer.status_code == 200 for answer in answers]


async def test_of_two_devices_that_open_a_page_at_once_one_studies(
    a_session_per_request: AsyncClient, book: None, db_session: AsyncSession
):
    client = a_session_per_request
    await subscribed(client, db_session)
    browsers = [Browser(client), Browser(client)]
    for browser in browsers:
        await browser.sign_in()

    answers = await asyncio.gather(*(browser.get(PAGE) for browser in browsers for _ in range(3)))

    first, second = (sorted(answer.status_code for answer in answers[at : at + 3]) for at in (0, 3))
    assert sorted([first, second]) == [[200] * 3, [409] * 3]


async def test_of_two_devices_that_move_study_at_once_one_gets_it(a_session_per_request: AsyncClient, db_session: AsyncSession):
    client = a_session_per_request
    await register(client)
    first, second, third = [Browser(client) for _ in range(3)]
    for browser in (first, second, third):
        await browser.sign_in()
        await browser.post(DEVICES, {"name": "جهاز"})
    await first.move_here()

    answers = await asyncio.gather(second.move_here(version=1), third.move_here(version=1))

    assert sorted(answer.status_code for answer in answers) == [200, 409]
    lost = next(answer for answer in answers if answer.status_code == 409)
    assert lost.json()["code"] == "study_device_changed"
    assert (lost.json()["study"]["version"], lost.json()["study"]["here"]) == (2, False)
    assert sum([(await browser.study())["here"] for browser in (first, second, third)]) == 1


async def test_a_move_waits_for_a_save_under_way(pair: tuple[Browser, Browser], db_session: AsyncSession, test_db_engine: Any):
    """D207, case 2: a save that was let in lands before the move, and none lands after it."""
    laptop, phone = pair
    student_id = await db_session.scalar(select(ActiveStudy.student_id))
    writing = AsyncSession(test_db_engine)
    held = service.StudySession(student_id, 0, await _browser_key(db_session), laptop.cookies["session_id"])
    await service.hold_place(writing, held, writes=True)

    moving = AsyncSession(test_db_engine)
    await moving.connection(execution_options={"isolation_level": "READ COMMITTED"})
    asked = asyncio.create_task(service._put(moving, student_id, await _phone_id(db_session), confirmed=False))
    await asyncio.sleep(0.3)
    assert not asked.done()

    await writing.commit()
    assert (await asked).version == 2
    await moving.commit()
    with pytest.raises(service.StudyElsewhereError):
        await service.hold_place(writing, held, writes=True)
    await writing.close()
    await moving.close()


async def _browser_key(db: AsyncSession) -> str:
    return (await db.scalars(select(StudentDevice.browser_key).order_by(StudentDevice.created_at))).first() or ""


async def _phone_id(db: AsyncSession) -> Any:
    return await db.scalar(select(StudentDevice.id).where(StudentDevice.name == "هاتفي"))


async def test_a_refused_write_takes_no_place(client: AsyncClient, book: None, db_session: AsyncSession):
    """Without a plan nothing is studied, so nothing is registered and no device is active."""
    await register(client)
    phone = await signed_in(client)

    assert said(await phone.get(PAGE)) == (403, "consent_required")
    assert said(await phone.put(PLACE, HERE)) == (403, "consent_required")
    await db_session.rollback()
    assert (await count(db_session, ActiveStudy), await count(db_session, StudentDevice)) == (0, 0)


async def test_a_fourth_device_cannot_study_until_one_is_removed(client: AsyncClient, book: None, db_session: AsyncSession):
    await subscribed(client, db_session)
    browsers = [await signed_in(client) for _ in range(4)]
    for browser in browsers[:3]:
        await browser.post(DEVICES, {"name": "جهاز"})
    fourth = browsers[3]

    assert said(await fourth.get(PAGE)) == (409, "device_not_registered")
    assert said(await fourth.move_here()) == (409, "device_not_registered")
    await browsers[0].get(PAGE)
    assert said(await fourth.move_here()) == (409, "device_not_registered")

    old = (await fourth.get(DEVICES)).json()["devices"][0]["id"]
    assert (await fourth.post(f"{DEVICES}/{old}/remove", {"password": PASSWORD})).status_code == 200
    assert (await fourth.get(PAGE)).status_code == 200
    assert (await fourth.study())["here"] is True


async def test_removing_the_study_device_ends_it_at_once_and_frees_the_place(
    pair: tuple[Browser, Browser], db_session: AsyncSession
):
    laptop, phone = pair
    laptop_id = (await phone.study())["active_device"]["id"]

    assert (await phone.post(f"{DEVICES}/{laptop_id}/remove", {"password": PASSWORD})).status_code == 200

    assert (await laptop.put(SHEET, sheet(1, "late"))).status_code == 401
    free = await phone.study()
    assert (free["active_device"], free["version"]) == (None, 2)
    assert (await phone.put(SHEET, sheet(1, "two"))).status_code == 200
    assert (await phone.study())["here"] is True


async def test_a_request_under_way_does_not_bring_a_removed_device_back(
    pair: tuple[Browser, Browser], db_session: AsyncSession
):
    """It was let in while its session lived, and asks for the place after the removal."""
    laptop, phone = pair
    student_id = await db_session.scalar(select(ActiveStudy.student_id))
    under_way = service.StudySession(student_id, 0, await _browser_key(db_session), laptop.cookies["session_id"])
    laptop_id = (await phone.study())["active_device"]["id"]
    await phone.post(f"{DEVICES}/{laptop_id}/remove", {"password": PASSWORD})

    with pytest.raises(Exception, match="Not authenticated"):
        await service.hold_place(db_session, under_way, writes=True)
    await db_session.rollback()
    assert await count(db_session, StudentDevice) == 1


async def test_unusual_switching_asks_for_the_password_and_bans_nobody(pair: tuple[Browser, Browser], db_session: AsyncSession):
    laptop, phone = pair
    for turn in range(UNUSUAL_MOVES):
        assert (await (phone, laptop)[turn % 2].move_here()).status_code == 200
    kinds = [kind for kind, _, _ in await events(db_session, LEDGER)]
    assert kinds.count("UnusualSwitchingDetected") == 1

    asked = await phone.move_here()
    assert said(asked) == (403, "study_confirmation_required")
    assert (await phone.study())["password_needed"] is True
    assert "كلمة المرور" in asked.json()["message"]
    assert said(await phone.move_here(password="not it")) == (403, "password_incorrect")
    # The device that studies goes on meanwhile.
    assert (await laptop.put(SHEET, sheet(1, "two"))).status_code == 200

    assert (await phone.move_here(password=PASSWORD)).status_code == 200
    assert (await laptop.move_here()).status_code == 200
    assert (await laptop.study())["password_needed"] is False


async def test_moves_of_another_day_are_not_unusual(pair: tuple[Browser, Browser], db_session: AsyncSession):
    laptop, phone = pair
    for turn in range(UNUSUAL_MOVES):
        await (phone, laptop)[turn % 2].move_here()
    await db_session.execute(update(StudyMove).values(moved_at=datetime.now(UTC) - timedelta(hours=25)))
    await db_session.commit()

    assert (await phone.move_here()).status_code == 200


async def test_guessing_the_password_through_a_move_is_stopped(pair: tuple[Browser, Browser]):
    _, phone = pair

    answers = [await phone.move_here(version=1, password=f"guess {turn}") for turn in range(6)]

    assert [answer.status_code for answer in answers] == [403] * 5 + [429]
    assert (await phone.move_here(version=1)).status_code == 200


async def test_an_exam_can_ask_that_the_move_was_confirmed(pair: tuple[Browser, Browser], db_session: AsyncSession):
    _, phone = pair
    student_id = await db_session.scalar(select(ActiveStudy.student_id))

    async def held() -> service.StudyDevice:
        place = await service._place(db_session, student_id)
        assert place is not None
        return place.study

    await phone.move_here()
    with pytest.raises(StudyConfirmationRequiredError):
        access.require_confirmed(await held())

    confirmed = await phone.move_here(password=PASSWORD)
    assert (confirmed.status_code, confirmed.json()["version"]) == (200, 2)
    access.require_confirmed(await held())


async def test_a_paper_photo_may_come_from_the_other_device(pair: tuple[Browser, Browser], db_session: AsyncSession):
    """D110, D160. No route uses it yet, so the rule itself is asked."""
    _, phone = pair
    caller: Any = object()

    assert await access.check_study_device(db_session, caller, StudyUse.PAPER_PHOTO) is None
    assert said(await phone.put(SHEET, sheet(1, "two"))) == (409, "study_on_another_device")


async def test_ending_the_study_devices_session_leaves_it_the_study_device(pair: tuple[Browser, Browser]):
    laptop, phone = pair
    await laptop.post("/api/v1/auth/logout")

    assert said(await phone.get(PAGE)) == (409, "study_on_another_device")
    await laptop.sign_in()
    assert (await laptop.get(PAGE)).status_code == 200


async def test_signing_in_elsewhere_does_not_push_the_study_session_out(pair: tuple[Browser, Browser], client: AsyncClient):
    """crudauth ends the session used longest ago when there are too many: an exam device without a connection is that."""
    laptop, _ = pair

    others = [await signed_in(client) for _ in range(6)]

    assert (await laptop.put(SHEET, sheet(1, "two"))).status_code == 200
    assert (await others[0].get(ME)).status_code == 401
    assert len(await auth.sessions.storage.get_user_sessions(1)) <= 5


async def test_each_sibling_studies_on_their_own(client: AsyncClient, book: None, db_session: AsyncSession):
    await subscribed(client, db_session)
    await subscribed(client, db_session, "omar_12")
    ahmad, omar = await signed_in(client), await signed_in(client, "omar_12")

    assert (await ahmad.put(PLACE, HERE)).status_code == 200
    assert (await omar.put(PLACE, HERE)).status_code == 200


async def test_a_session_that_names_no_browser_cannot_study(client: AsyncClient, book: None, db_session: AsyncSession):
    await subscribed(client, db_session)
    phone = await signed_in(client)
    await auth.sessions.modify_session(phone.cookies["session_id"], lambda session: session.metadata.pop("browser"))

    assert said(await phone.get(PAGE)) == (403, "sign_in_again")
    assert said(await phone.move_here(version=0)) == (403, "sign_in_again")


async def test_a_page_of_one_sibling_does_nothing_in_the_others_session(
    client: AsyncClient, book: None, db_session: AsyncSession
):
    """D157: Ahmad's tab was open when Omar signed in on the same tablet, and still has writing to save."""
    ahmad = (await subscribed(client, db_session)).json()["id"]
    await subscribed(client, db_session, "omar_12")
    tablet = await signed_in(client)
    old_session = tablet.cookies["session_id"]
    await tablet.sign_in("omar_12")

    saved = await tablet.send("PUT", SHEET, json=sheet(0, "Ahmad's"), headers={"X-Student-Id": ahmad})
    read = await tablet.send("GET", ME, headers={"X-Student-Id": ahmad})

    assert said(saved) == said(read) == (409, "another_account")
    assert "omar" not in read.text
    assert await count(db_session, Sheet) == await count(db_session, BookPlace) == 0
    # The account before is locked the moment the other signs in.
    tablet.cookies["session_id"] = old_session
    assert (await tablet.get(ME)).status_code == 401
