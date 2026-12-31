"""Make ready students for a look at the platform on one's own machine. DEVELOPMENT ONLY.

Run it from ``backend/``, with the settings of the API it is meant for:

    python -m scripts.demo_students

It walks the real sign-up (start, the development code, confirm, finish), gives the consent of an adult student and
grants the Pro plan for a year, each through the function the API itself calls, so nothing here is a shortcut round a
rule. It refuses to run anywhere but development: the accounts have a password that is printed, and a phone and an email
that belong to nobody. Running it again changes nothing for an account that is already there. An account of one of these
names with a password of its own is somebody's: it is left alone, and that is said.
"""

import asyncio
import sys
import uuid
from dataclasses import dataclass
from datetime import date
from pathlib import Path

backend_dir = Path(__file__).parent.parent
sys.path.append(str(backend_dir))

from crudauth import verify_password_async  # noqa: E402
from sqlalchemy import select  # noqa: E402

from scripts.create_first_superuser import create_first_superuser  # noqa: E402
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
from src.modules.s01_identity.student.models import Student  # noqa: E402
from src.modules.s01_identity.user.models import User  # noqa: E402
from src.modules.s04_entitlements import service as entitlements  # noqa: E402
from src.modules.s04_entitlements.catalogue import Plan  # noqa: E402
from src.modules.s04_entitlements.constants import EntitlementState  # noqa: E402

PASSWORD = "Local-look-2026!"
"""Printed at the end, and of no use anywhere real: the script runs only in development."""
BIRTH_DATE = date(2000, 1, 1)


@dataclass(frozen=True)
class Demo:
    username: str
    name: str
    grade: int
    phone: str
    email: str


STUDENTS = (
    Demo("demo12", "طالب تجريبي 12", 12, "0790000012", "demo12@example.com"),
    Demo("demo11", "طالب تجريبي 11", 11, "0790000011", "demo11@example.com"),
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
            SignupFinish(signup_token=token, name=one.name, grade=one.grade, adult=True),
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
    await _consent(student_id)
    await _plan(student_id, one.username)

    return f"  username: {one.username}   password: {PASSWORD}   grade {one.grade}   ({'new' if made else 'was there'})"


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
