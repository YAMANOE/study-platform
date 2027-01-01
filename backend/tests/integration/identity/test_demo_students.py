"""scripts/demo_students.py: two students to log in with on a development machine, made by the real rules."""

import re
from collections.abc import Callable
from subprocess import CompletedProcess
from typing import Any

import pytest
from crudauth.exceptions import PasswordPolicyException
from httpx import AsyncClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

import scripts.demo_students as script
import scripts.grant_plan as grant_script
from scripts.seed_errors import SeedError
from src.modules.s01_identity.consent.models import Consent
from src.modules.s01_identity.contact.exceptions import EmailInUseError
from src.modules.s01_identity.contact.models import DevelopmentMessage
from src.modules.s01_identity.ledger import LEDGER as IDENTITY
from src.modules.s01_identity.signup.models import Signup
from src.modules.s01_identity.student.exceptions import UsernameTakenError
from src.modules.s01_identity.student.models import Student
from src.modules.s01_identity.user.models import User
from src.modules.s04_entitlements.catalogue import Plan
from src.modules.s04_entitlements.ledger import LEDGER as ENTITLEMENTS
from src.modules.s04_entitlements.models import Entitlement
from src.modules.s11_progress.ledger import LEDGER as PROGRESS
from src.modules.s11_progress.planner.models import PlanTask
from tests.fixtures.accounts import reset_password_budget
from tests.fixtures.signup import register
from tests.integration.entitlements.helpers import events, hold
from tests.integration.library.conftest import Shelf, shelf  # noqa: F401
from tests.integration.planner.conftest import fill
from tests.unit.scripts.seed_helpers import run_script, script_environment

ADMIN = {
    "ADMIN_NAME": "Local staff",
    "ADMIN_EMAIL": "local-staff@example.com",
    "ADMIN_USERNAME": "local_staff",
    "ADMIN_PASSWORD": "Str0ngAdmin!",
}
LINE = re.compile(r"username: (\S+)\s+password: (\S+)\s+grade (\d+)\s+\((new|was there)\)")
DEMO = script.STUDENTS[0]

pytestmark = pytest.mark.usefixtures("fresh_login_lockout")

Run = Callable[..., CompletedProcess[str]]


@pytest.fixture
def run(test_db_url: str, db_session: AsyncSession) -> Run:
    """The script as a person runs it: a process of its own, on the test's database."""

    def once(**extra: str) -> CompletedProcess[str]:
        return run_script("demo_students", script_environment(test_db_url, **{**ADMIN, **extra}))

    return once


@pytest.fixture
async def in_this_process(monkeypatch: pytest.MonkeyPatch, db_session: AsyncSession, test_superuser: dict[str, Any]) -> None:
    sessions = async_sessionmaker(bind=db_session.bind, class_=AsyncSession, expire_on_commit=False)
    monkeypatch.setattr(script, "local_session", sessions)
    monkeypatch.setattr(grant_script, "local_session", sessions)
    monkeypatch.setattr(script.settings, "ADMIN_USERNAME", test_superuser["username"])


async def rows(db: AsyncSession) -> dict[str, int]:
    kept = (User, Student, Signup, DevelopmentMessage, Consent, Entitlement)

    return {one.__name__: await db.scalar(select(func.count()).select_from(one)) or 0 for one in kept}


async def test_two_students_log_in_with_what_is_printed_and_a_second_run_changes_nothing(
    run: Run, client: AsyncClient, db_session: AsyncSession
):
    first = run()
    assert first.returncode == 0, first.stderr
    printed = LINE.findall(first.stdout)
    assert [(name, grade, state) for name, _, grade, state in printed] == [("demo12", "12", "new"), ("demo11", "11", "new")]

    for username, password, grade, _ in printed:
        client.cookies.clear()
        entered = await client.post("/api/v1/auth/login", data={"username": username, "password": password})
        assert entered.status_code == 200, entered.text
        await reset_password_budget(entered.json()["id"])
        me = (await client.get("/api/v1/students/me")).json()
        assert (me["username"], me["grade"], me["adult"], me["email_verified"]) == (username, int(grade), True, True)
        consent = (await client.get("/api/v1/students/me/consent")).json()
        assert (consent["in_force"], consent["consent"]["kind"]) == (True, "self")
        assert (await client.get("/api/v1/entitlements/me")).json()["current"]["plan"] == "pro"

    # The steps of the real sign-up, each recorded as the API records it.
    recorded = [kind for kind, _, _ in await events(db_session, IDENTITY)]
    assert recorded.count("SignupStarted") == recorded.count("ConsentGiven") == 2
    assert [kind for kind, _, _ in await events(db_session, ENTITLEMENTS)] == ["EntitlementActivated"] * 2

    before, said = await rows(db_session), await events(db_session, IDENTITY)
    again = run()
    assert again.returncode == 0, again.stderr
    assert [(name, password) for name, password, *_ in LINE.findall(again.stdout)] == [(n, p) for n, p, *_ in printed]
    assert again.stdout.count("(was there)") == 2
    assert await rows(db_session) == before
    assert await events(db_session, IDENTITY) == said
    assert len(await events(db_session, ENTITLEMENTS)) == 2


@pytest.mark.parametrize("environment", ["staging", "production"])
async def test_it_refuses_outside_development_and_makes_nothing(run: Run, db_session: AsyncSession, environment: str):
    refused = run(ENVIRONMENT=environment, SECRET_KEY="k7Qm2vXz9Lr4Tn8Wp3Yc6Hd1Bf5Gs0Ja", SESSION_SECURE_COOKIES="true")

    assert refused.returncode == 1
    assert f"Refused: ENVIRONMENT is {environment}." in refused.stderr
    assert "password" not in refused.stdout
    assert set((await rows(db_session)).values()) == {0}


async def test_what_the_sign_up_refuses_is_not_done(
    in_this_process: None, client: AsyncClient, db_session: AsyncSession, make_account: Callable[..., Any]
):
    # The name belongs to an account that is no student.
    await make_account(name="Staff", username=DEMO.username, email="staff@example.com", password="Str0ngAdmin!")
    with pytest.raises(UsernameTakenError):
        await script.make(DEMO)
    # The email belongs to another student.
    other = script.Demo("demo_free", DEMO.name, 12, "stem", DEMO.phone, "ahmad_11@example.com")
    await register(client, channel="email")
    with pytest.raises(EmailInUseError):
        await script.make(other)

    assert await db_session.scalar(select(func.count()).select_from(Student)) == 1
    assert await db_session.scalar(select(func.count()).select_from(Consent)) == 0
    assert await db_session.scalar(select(func.count()).select_from(Entitlement)) == 0


async def test_a_password_the_sign_up_refuses_makes_nothing(
    in_this_process: None, db_session: AsyncSession, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.setattr(script, "PASSWORD", DEMO.username)
    with pytest.raises(PasswordPolicyException):
        await script.make(DEMO)
    assert await db_session.scalar(select(func.count()).select_from(Student)) == 0


async def test_somebodys_own_account_of_that_name_is_left_alone(
    in_this_process: None, client: AsyncClient, db_session: AsyncSession
):
    """A person signed up as demo12 with a password of their own: nothing is given to it, and no wrong password said."""
    await register(client, DEMO.username)
    with pytest.raises(SeedError, match="another password"):
        await script.make(DEMO)
    assert await db_session.scalar(select(func.count()).select_from(Consent)) == 0
    assert await db_session.scalar(select(func.count()).select_from(Entitlement)) == 0


async def test_each_gets_a_study_plan_and_a_second_run_leaves_it(
    in_this_process: None,
    db_session: AsyncSession,
    shelf: Shelf,  # noqa: F811
):
    one = next(one for one in script.STUDENTS if one.grade == 11)
    # Without a book there is nothing to plan, which is said and is no failure.
    assert "no study plan" in await script.make(one)
    await fill(shelf, db_session)
    assert "no study plan" not in await script.make(one)

    async def tasks() -> list[tuple[Any, ...]]:
        kept = await db_session.execute(
            select(PlanTask.id, PlanTask.origin, PlanTask.day, PlanTask.start_minute, PlanTask.version).order_by(PlanTask.id)
        )
        return [tuple(row) for row in kept]

    first = await tasks()
    assert [origin for _, origin, *_ in first].count("student") == 3
    assert [origin for _, origin, *_ in first].count("planner") >= 5
    assert [day for _, origin, day, *_ in first if origin == "student"].count(None) == 1
    # One of them is on today with no hour, so the day's page does not open empty when the plan begins tomorrow.
    by_hand = [(day, start) for _, origin, day, start, _ in first if origin == "student"]
    assert sum(1 for day, start in by_hand if day is not None and start is None) == 1
    recorded = await events(db_session, PROGRESS)
    assert [kind for kind, _, _ in recorded] == ["PlanSettingsSaved", "PlanApplied", *["PlanTaskAdded"] * 3]

    await script.make(one)
    assert await tasks() == first
    assert await events(db_session, PROGRESS) == recorded


async def test_the_home_of_a_demo_student_has_no_empty_card(
    in_this_process: None,
    client: AsyncClient,
    db_session: AsyncSession,
    shelf: Shelf,  # noqa: F811
):
    one = next(one for one in script.STUDENTS if one.grade == 11)
    await fill(shelf, db_session)
    await script.make(one)
    entered = await client.post("/api/v1/auth/login", data={"username": one.username, "password": script.PASSWORD})
    assert entered.status_code == 200, entered.text
    await reset_password_budget(entered.json()["id"])

    async def home() -> dict[str, Any]:
        answer = await client.get("/api/v1/progress/home")
        assert answer.status_code == 200, answer.text
        return dict(answer.json())

    seen = await home()
    assert seen["stopped"]["lesson"] is not None
    assert {one["state"] for one in seen["today_tasks"]} >= {"done", "planned"}
    assert all(day["planned"] > 0 for day in seen["tasks"]["days"])
    assert 0 < seen["tasks"]["done"] < seen["tasks"]["planned"]
    days, weeks = seen["practice"]["days"], seen["practice"]["weeks"]
    assert all(point["right"] > 0 and point["wrong"] > 0 for point in [*days["points"], *weeks["points"]])
    assert days["change"] is not None
    assert days["with_help"] > 0
    assert days["solution_opened"] > 0
    assert sum(1 for book in seen["books"] if book["place"]) >= 2
    assert [(exam["score"], exam["total_marks"]) for exam in seen["exams"]] == [(2, 3), (2, 4)]

    # Each sheet reads the same rows, and every lesson of them has its name.
    practice = (await client.get("/api/v1/progress/practice")).json()
    assert practice["count"]["right"] == days["right"]
    assert all(row["lesson"] is not None for row in practice["rows"])
    book = (await client.get(f"/api/v1/progress/books/{seen['stopped']['book_id']}")).json()
    assert "done" in {lesson["state"] for lesson in book["lessons"]}

    await script.make(one)
    assert await home() == seen


async def test_a_smaller_plan_is_said_and_not_taken_for_pro(in_this_process: None, db_session: AsyncSession):
    await script._sign_up(DEMO)
    student_id = await script._student_id(DEMO.username)
    assert student_id is not None
    await hold(db_session, student_id, Plan.BASIC)

    with pytest.raises(SeedError, match="overlaps"):
        await script.make(DEMO)
