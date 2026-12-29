"""Every exam endpoint behind its feature key (Student-Plans-AR.md, docs/api-entitlements.md section 5)."""

from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.routing import APIRoute
from httpx import AsyncClient, Response
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from src.modules.s01_identity.consent.models import Consent
from src.modules.s04_entitlements.catalogue import Plan
from src.modules.s04_entitlements.models import Entitlement
from src.modules.s05_library.models import BookEdition
from src.modules.s09_exams.routes import router
from tests.integration.entitlements.helpers import consented, hold, said
from tests.integration.exams.conftest import Publish
from tests.integration.exams.helpers import Seat, Time, seat
from tests.integration.library.conftest import BOOK, Shelf, shelf  # noqa: F401
from tests.integration.practice.test_lesson_flow import fill
from tests.integration.skeleton.test_students import register

Call = Callable[[Seat], Awaitable[Response]]

BEFORE: dict[str, Call] = {"list": lambda one: one.get(), "exam": lambda one: one.get("/TEST-1")}
DURING: dict[str, Call] = {
    "open": lambda one: one.open(),
    "presence": lambda one: one.here(),
    "answer": lambda one: one.choose("q1", "a"),
    "mark": lambda one: one.mark("q1"),
    "move": lambda one: one.move(),
    "submit": lambda one: one.submit(),
}
AFTER: dict[str, Call] = {"result": lambda one: one.result()}
START: dict[str, Call] = {"start": lambda one: one.start()}


def test_every_route_is_called_here():
    assert len([route for route in router.routes if isinstance(route, APIRoute)]) == len(BEFORE | DURING | AFTER | START)


async def end_plans(db: AsyncSession) -> None:
    ended = datetime.now(UTC) - timedelta(days=90)
    await db.execute(update(Entitlement).values(starts_at=ended - timedelta(days=30), ends_at=ended))
    await db.commit()


async def withdraw(db: AsyncSession) -> None:
    await db.execute(update(Consent).values(withdrawn_at=datetime.now(UTC), withdrawn_by="student"))
    await db.commit()


@pytest.fixture
async def newcomer(
    time: Time, publish: Publish, a_session_per_request: AsyncClient, db_session: AsyncSession, fresh_login_lockout
):
    """A student with neither consent nor a plan."""
    registered = await register(a_session_per_request)
    await publish()
    async with seat(time) as one:
        one.id = registered.json()["id"]  # type: ignore[attr-defined]
        yield one


@pytest.mark.parametrize("name", list(BEFORE | START))
async def test_without_consent_or_a_plan(newcomer: Seat, db_session: AsyncSession, name: str):
    call = (BEFORE | START)[name]

    assert said(await call(newcomer)) == (403, "consent_required")
    await consented(db_session, newcomer.id)  # type: ignore[attr-defined]
    refused = await call(newcomer)
    assert said(refused) == (403, "subscription_required")
    assert refused.json()["feature"] == ("exam.session" if name == "start" else "exam.scopes")
    await hold(db_session, newcomer.id, Plan.BASIC)  # type: ignore[attr-defined]
    assert (await call(newcomer)).status_code in (200, 201)


async def test_a_running_exam_outlives_the_plan_and_no_new_one_starts(phone: Seat, publish: Publish, db_session: AsyncSession):
    """D199, D200: the right given at the start holds until the submission."""
    await publish(id="TEST-2")
    await phone.start()
    await end_plans(db_session)

    assert said(await phone.start("TEST-2")) == (403, "subscription_required")
    for name, call in DURING.items():
        assert (await call(phone)).status_code == 200, name
    # What the student did stays theirs to read (D196).
    assert (await phone.result()).status_code == 200
    assert (await phone.get()).status_code == 200


async def test_nothing_outlives_consent(phone: Seat, db_session: AsyncSession):
    await phone.start()
    await withdraw(db_session)

    for name, call in (BEFORE | DURING | AFTER).items():
        assert said(await call(phone)) == (403, "consent_required"), name


async def test_nobody_is_signed_in(phone: Seat):
    await phone.start()
    phone.client.cookies.clear()

    for name, call in (BEFORE | START | DURING | AFTER).items():
        assert (await call(phone)).status_code == 401, name


async def test_the_exam_of_the_trial_lesson_is_open_to_everyone(
    newcomer: Seat,
    publish: Publish,
    shelf: Shelf,  # noqa: F811
    db_session: AsyncSession,
):
    await fill(shelf, db_session)
    await db_session.execute(update(BookEdition).where(BookEdition.id == BOOK).values(trial_first_page=10, trial_last_page=12))
    await db_session.commit()
    await publish(id="TRIAL", kind="lesson", lesson={"book_id": BOOK, "first_page": 10})
    await publish(id="OTHER", kind="lesson", lesson={"book_id": BOOK, "first_page": 20})

    listed = await newcomer.get(f"?book={BOOK}&first_page=10")
    assert [one["id"] for one in listed.json()["exams"]] == ["TRIAL"]
    assert said(await newcomer.get(f"?book={BOOK}&first_page=20")) == (403, "consent_required")
    assert said(await newcomer.get()) == (403, "consent_required")
    assert (await newcomer.get("/TRIAL")).json()["lesson"] == {"book_id": BOOK, "first_page": 10}
    assert said(await newcomer.start("OTHER")) == (403, "consent_required")
    assert (await newcomer.start("TRIAL")).status_code == 201
    for name, call in (DURING | AFTER).items():
        assert (await call(newcomer)).status_code == 200, name


@pytest.mark.parametrize("name", ["presence", "answer", "mark", "move", "submit", "start"])
async def test_a_write_needs_its_operation_id_and_the_csrf_token(phone: Seat, name: str):
    await phone.start()
    paths = {
        "start": ("POST", "/TEST-1/attempts"),
        "answer": ("PUT", f"{phone.at}/answers"),
        "mark": ("PUT", f"{phone.at}/marks"),
    }
    method, path = paths.get(name, ("POST", f"{phone.at}/{name}"))
    body = {
        "answer": {"question_id": "q1", "option_id": "a", "sequence": 1},
        "mark": {"question_id": "q1", "marked": True},
        "presence": {},
    }.get(name)
    url = f"/api/v1/exams{path}"

    without_id = await phone.client.request(method, url, json=body, headers={"X-CSRF-Token": phone.csrf})
    without_token = await phone.client.request(method, url, json=body, headers={"Idempotency-Key": "x"})

    assert said(without_id) == (400, "operation_id_required")
    assert without_token.status_code == 403
