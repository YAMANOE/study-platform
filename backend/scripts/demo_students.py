"""Make ready students for a look at the platform on one's own machine. DEVELOPMENT ONLY.

Run it from ``backend/``, with the settings of the API it is meant for:

    python -m scripts.demo_students

It walks the real sign-up (start, the development code, confirm, finish), gives the consent of an adult student and
grants the Pro plan for a year, each through the function the API itself calls, so nothing here is a shortcut round a
rule. It refuses to run anywhere but development: the accounts have a password that is printed, and a phone and an email
that belong to nobody. Each student also gets free hours, a plan made by the planner and three tasks added by
hand, and weeks of invented work behind them (``scripts.demo_history``), when the library has books of their grade.
Running it again on the same day changes nothing for an account that is already there. An account of one of these names
with a password of its own is somebody's: it is left alone, and that is said.
"""

import asyncio
import sys
import uuid
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

backend_dir = Path(__file__).parent.parent
sys.path.append(str(backend_dir))

from crudauth import verify_password_async  # noqa: E402
from sqlalchemy import select  # noqa: E402

from scripts.create_first_superuser import create_first_superuser  # noqa: E402
from scripts.demo_history import fill  # noqa: E402
from scripts.grant_plan import grant_plan  # noqa: E402
from scripts.seed_errors import SeedError  # noqa: E402
from src.infrastructure.config.settings import settings  # noqa: E402
from src.infrastructure.database.initialize import close_database  # noqa: E402
from src.infrastructure.database.registry import import_models  # noqa: E402
from src.infrastructure.database.session import local_session  # noqa: E402
from src.infrastructure.handover import drain  # noqa: E402
from src.modules.common.exceptions import DomainError  # noqa: E402
from src.modules.s01_identity.consent import service as consent  # noqa: E402
from src.modules.s01_identity.consent.constants import TEXT_VERSION  # noqa: E402
from src.modules.s01_identity.consent.schemas import SelfConsent  # noqa: E402
from src.modules.s01_identity.contact.constants import Channel  # noqa: E402
from src.modules.s01_identity.contact.senders import in_development, last_development_code  # noqa: E402
from src.modules.s01_identity.signup import service as signup  # noqa: E402
from src.modules.s01_identity.signup.schemas import SignupCodeConfirm, SignupFinish, SignupStart  # noqa: E402
from src.modules.s01_identity.student.constants import AccountKind  # noqa: E402
from src.modules.s01_identity.student.models import Student  # noqa: E402
from src.modules.s01_identity.student.service import mark_account  # noqa: E402
from src.modules.s01_identity.user.models import User  # noqa: E402
from src.modules.s04_entitlements import service as entitlements  # noqa: E402
from src.modules.s04_entitlements.catalogue import Plan  # noqa: E402
from src.modules.s04_entitlements.constants import EntitlementState  # noqa: E402
from src.modules.s05_library.service import list_activities  # noqa: E402
from src.modules.s11_progress.planner import rounds, tasks  # noqa: E402
from src.modules.s11_progress.planner.schemas import (  # noqa: E402
    FreeTime,
    Place,
    PlanApply,
    PlanSettings,
    ProtectedTime,
    TaskAdd,
)

PASSWORD = "Local-look-2026!"
"""Printed at the end, and of no use anywhere real: the script runs only in development."""
BIRTH_DATE = date(2000, 1, 1)


@dataclass(frozen=True)
class Demo:
    username: str
    name: str
    grade: int
    track: str | None
    phone: str
    email: str


STUDENTS = (
    Demo("demo12", "طالب تجريبي 12", 12, "stem", "0790000012", "demo12@example.com"),
    Demo("demo11", "طالب تجريبي 11", 11, None, "0790000011", "demo11@example.com"),
)


async def _student_id(username: str) -> uuid.UUID | None:
    async with local_session() as db:
        found: uuid.UUID | None = await db.scalar(
            select(Student.id).join(User, User.id == Student.account_id).where(User.username == username)
        )
        return found


async def _refuse_somebodys_own(username: str) -> None:
    """
    Raises:
        SeedError: The account does not open with the password that is printed, so it is not the demo one.
    """
    async with local_session() as db:
        kept = await db.scalar(select(User.hashed_password).where(User.username == username))
    if kept is None or not await verify_password_async(PASSWORD, kept):
        raise SeedError(f"{username} is there with another password, so nothing was given to it.")


async def _sign_up(one: Demo) -> None:
    async with local_session() as db:
        started = await signup.start(
            db,
            uuid.uuid4(),
            SignupStart(
                username=one.username, password=PASSWORD, family_phone=one.phone, email=one.email, channel=Channel.EMAIL
            ),
        )
    token = started.body["signup_token"]
    # The code is written after the answer, by work that was handed over.
    await drain()
    code = await last_development_code(one.email)
    if code is None:
        raise SeedError(f"No development code was written for {one.username}.")

    async with local_session() as db:
        await signup.confirm(db, uuid.uuid4(), SignupCodeConfirm(signup_token=token, code=code))
    async with local_session() as db:
        await signup.finish(
            db,
            uuid.uuid4(),
            SignupFinish(signup_token=token, name=one.name, grade=one.grade, track=one.track, adult=True),
        )


async def _consent(student_id: uuid.UUID) -> None:
    async with local_session() as db:
        if await consent.has_consent(db, student_id):
            return
        asked = SelfConsent(birth_date=BIRTH_DATE, text_version=TEXT_VERSION, agreed=True)
        await consent.give_as_student(db, student_id, uuid.uuid4(), asked)


async def _plan(student_id: uuid.UUID, username: str) -> None:
    async with local_session() as db:
        held = (await entitlements.read_history(db, student_id)).entitlements
    if any(one.state is EntitlementState.ACTIVE and one.plan is Plan.PRO for one in held):
        return
    await grant_plan(username, Plan.PRO, by=settings.ADMIN_USERNAME, days=365)


def _hours(subject: str) -> PlanSettings:
    """Every afternoon, shorter on Friday and Saturday, and a private lesson on Wednesday."""
    school_days = [FreeTime(weekday=day, start_minute=15 * 60, end_minute=20 * 60) for day in range(5)]
    weekend = [FreeTime(weekday=day, start_minute=14 * 60, end_minute=17 * 60) for day in (5, 6)]
    lesson = ProtectedTime(label="حصة خصوصية", subject=subject, weekday=3, start_minute=16 * 60, end_minute=17 * 60 + 30)

    return PlanSettings(daily_limit_minutes=120, session_minutes=45, free=school_days + weekend, protected=[lesson])


async def _study_plan(student_id: uuid.UUID, grade: int) -> bool:
    """A week to look at: the student's hours, the planner's plan, and three tasks by hand. Whether there is one now."""
    now = datetime.now(UTC)
    async with local_session() as db:
        today = tasks.Now.at(now).day
        if not (await tasks.read_plan(db, student_id, today, today, now)).empty:
            return True
        setup = await rounds.read_setup(db, student_id, grade, now)
        if not setup.subjects:
            return False
        subject = setup.subjects[0]
        settings = _hours(subject.subject)
        seen = await rounds.preview(db, student_id, grade, settings, now)
        asked = PlanApply(version=setup.version, settings=settings, fingerprint=seen.fingerprint)
        await rounds.apply(db, student_id, grade, uuid.uuid4(), asked, now)

    lesson = subject.lessons[0]
    async with local_session() as db:
        questions = await list_activities(db, lesson.book_id, lesson.first_page)
    # One on today with no hour: a plan made in the evening begins tomorrow, and today's page would open empty.
    when = [(today, None), (today + timedelta(days=1), 19 * 60), (None, None)]
    for question, (day, start) in zip(questions[-3:], when, strict=False):
        place = Place(book_id=lesson.book_id, activity_id=question.activity_id)
        async with local_session() as db:
            by_hand = TaskAdd(place=place, day=day, start_minute=start, minutes=30)
            await tasks.add_task(db, student_id, uuid.uuid4(), by_hand, now)

    return True


async def make(one: Demo) -> str:
    """Make the student if there is none of that name, then the consent and the plan. Answers the line to print."""
    student_id = await _student_id(one.username)
    made = student_id is None
    if made:
        await _sign_up(one)
        student_id = await _student_id(one.username)
    if student_id is None:
        raise SeedError(f"{one.username} was not made.")
    if not made:
        await _refuse_somebodys_own(one.username)
    async with local_session() as db, db.begin():
        await mark_account(db, student_id, AccountKind.DEMO)
    await _consent(student_id)
    await _plan(student_id, one.username)
    planned = await _study_plan(student_id, one.grade)
    async with local_session() as db:
        await fill(db, student_id, one.grade, datetime.now(UTC))
    week = "" if planned else "   no book of this grade yet, so no study plan: load the books and run this again"

    return f"  username: {one.username}   password: {PASSWORD}   grade {one.grade}   ({'new' if made else 'was there'}){week}"


async def main() -> None:
    if not in_development():
        print(f"Refused: ENVIRONMENT is {settings.ENVIRONMENT.value}. Demo students are for development only.", file=sys.stderr)
        raise SystemExit(1)

    import_models()
    try:
        await create_first_superuser()
        lines = [await make(one) for one in STUDENTS]
    except (SeedError, DomainError) as error:
        print(f"Demo students were not made: {type(error).__name__}: {error}", file=sys.stderr)
        raise SystemExit(1) from error
    finally:
        await drain()
        await close_database()

    print("Demo students (development only):")
    print("\n".join(lines))


if __name__ == "__main__":
    asyncio.run(main())
