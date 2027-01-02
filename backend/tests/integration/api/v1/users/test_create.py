import asyncio
import logging
import traceback
import uuid

import pytest
from crudauth import PasswordPolicy, Principal
from faker import Faker
from httpx import AsyncClient, Response
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from src.infrastructure.auth import password_policy as policy_module
from src.infrastructure.auth.dependencies import get_current_principal
from src.interfaces.main import app
from src.modules.s01_identity.ledger import LEDGER
from src.modules.s01_identity.user.crud import crud_users
from src.modules.s01_identity.user.exceptions import UserExistsError
from src.modules.s01_identity.user.models import User

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

fake = Faker()
pytestmark = pytest.mark.asyncio


def generate_unique_user_data(prefix="user"):
    """Generate unique user data for testing."""
    unique_id = uuid.uuid4().hex[:6]
    return {
        "name": f"Test {prefix.capitalize()} {unique_id}",
        "username": f"{prefix}{unique_id}",
        "email": f"{prefix}.user.{unique_id}@example.com",
        "password": "Password123!",
    }


USERS = "/api/v1/users/"


async def create(client: AsyncClient, user: dict, operation: uuid.UUID | None = None) -> Response:
    return await client.post(USERS, json=user, headers={"Idempotency-Key": str(operation or uuid.uuid4())})


@pytest.fixture
def staff(superuser_auth_client: AsyncClient) -> AsyncClient:
    """A client signed in as an owner, who manages the team (D150)."""
    return superuser_auth_client


@pytest.fixture
def racing_staff(a_session_per_request: AsyncClient, test_superuser: dict) -> AsyncClient:
    """The same, with a database session for each request."""
    app.dependency_overrides[get_current_principal] = lambda: Principal(
        user_id=test_superuser["id"], transport="session", is_superuser=True
    )

    return a_session_per_request


async def test_an_anonymous_call_is_refused_and_creates_nothing(client: AsyncClient, db_session: AsyncSession):
    """The base let anyone create an account here. Students have their own route."""
    refused = await create(client, generate_unique_user_data())

    assert refused.status_code == 401
    assert await db_session.scalar(select(func.count()).select_from(User)) == 0


async def test_an_account_without_the_permission_is_refused(auth_client: AsyncClient, db_session: AsyncSession):
    user_data = generate_unique_user_data()

    refused = await create(auth_client, user_data)

    assert refused.status_code == 403
    assert await db_session.scalar(select(User).where(User.username == user_data["username"])) is None


async def test_create_user_success(staff: AsyncClient, db_session: AsyncSession):
    """Staff get the account back, without its password, and one event is recorded."""
    user_data = generate_unique_user_data()

    response = await create(staff, user_data)

    assert response.status_code == 201
    stored = await db_session.scalar(select(User).where(User.username == user_data["username"]))
    assert stored is not None
    assert stored.email == user_data["email"]
    assert (response.json()["id"], response.json()["is_superuser"]) == (stored.id, False)
    assert user_data["password"] not in response.text
    assert "hashed_password" not in response.json()
    event = (await db_session.execute(select(LEDGER.outbox))).one()
    assert (event.event_type, event.record_id) == ("StaffAccountCreated", str(stored.id))


async def test_the_operation_id_is_required(staff: AsyncClient):
    answer = await staff.post(USERS, json=generate_unique_user_data())

    assert (answer.status_code, answer.json()["code"]) == (400, "operation_id_required")


async def test_a_repeated_operation_creates_one_account(staff: AsyncClient, db_session: AsyncSession):
    user_data, operation = generate_unique_user_data(), uuid.uuid4()

    first = await create(staff, user_data, operation)
    again = await create(staff, user_data, operation)
    other = await create(staff, generate_unique_user_data(), operation)

    assert (again.status_code, again.json()) == (201, first.json())
    assert again.headers["Idempotency-Replayed"] == "true"
    assert (other.status_code, other.json()["code"]) == (409, "operation_id_conflict")
    assert await db_session.scalar(select(func.count()).select_from(LEDGER.outbox)) == 1


async def test_create_user_invalid_email(staff: AsyncClient, db_session: AsyncSession):
    """Test user creation with invalid email format."""
    user_data = generate_unique_user_data()
    user_data["email"] = "invalid-email"

    logger.info("Testing user creation with invalid email")
    response = await create(staff, user_data)

    assert response.status_code == 422
    data = response.json()
    assert "detail" in data


async def test_create_user_duplicate_username(staff: AsyncClient, db_session: AsyncSession, test_user: dict):
    """Test user creation with duplicate username."""
    user_data = generate_unique_user_data()
    user_data["username"] = test_user["username"]

    logger.info(f"Testing user creation with duplicate username: {user_data['username']}")
    response = await create(staff, user_data)

    assert response.status_code == 409
    assert response.json()["detail"] == "A user with this email or username already exists."


async def test_a_registered_address_is_a_conflict_that_creates_nothing(
    staff: AsyncClient, db_session: AsyncSession, test_user: dict
):
    """The caller manages the team, so they are told rather than answered as if it had worked."""
    user_data = {**generate_unique_user_data(), "email": test_user["email"]}

    response = await create(staff, user_data)

    assert response.status_code == 409
    assert response.json()["detail"] == UserExistsError.public_detail
    assert await db_session.scalar(select(User).where(User.username == user_data["username"])) is None


async def test_create_superuser(staff: AsyncClient, db_session: AsyncSession):
    """Test superuser creating another superuser via API and database."""
    user_data = generate_unique_user_data("admin")

    logger.info(f"Testing user creation with username: {user_data['username']}")
    response = await create(staff, user_data)

    assert response.status_code == 201
    user_in_db = await db_session.scalar(select(User).where(User.username == user_data["username"]))
    assert user_in_db is not None, "User not found in database"
    user_in_db.is_superuser = True
    await db_session.commit()
    await db_session.refresh(user_in_db)

    assert user_in_db.is_superuser is True


@pytest.fixture
def every_class_required(monkeypatch):
    """The policy with every ``PASSWORD_REQUIRE_*`` setting on, which is still supported."""
    strict = PasswordPolicy(
        min_length=8, require_uppercase=True, require_lowercase=True, require_digit=True, require_special=True
    )
    monkeypatch.setattr(policy_module, "password_policy", strict)


@pytest.mark.parametrize("password", ["password", "12345678", "كلمةسهلة"])
async def test_eight_characters_of_any_kind_are_enough(staff: AsyncClient, password: str):
    assert (await create(staff, {**generate_unique_user_data(), "password": password})).status_code == 201


async def test_a_password_equal_to_the_username_is_refused(staff: AsyncClient):
    user_data = generate_unique_user_data()

    assert (await create(staff, {**user_data, "password": user_data["username"].upper()})).status_code == 422


@pytest.mark.usefixtures("every_class_required")
@pytest.mark.parametrize(
    ("password", "requirement"),
    [
        ("password123!", "uppercase"),
        ("PASSWORD123!", "lowercase"),
        ("Password!!!!", "digit"),
        ("Password1234", "special"),
        ("Senhaé123", "special"),
    ],
)
async def test_signup_rejects_a_password_missing_a_required_class(
    staff: AsyncClient, db_session: AsyncSession, password: str, requirement: str
):
    """The policy names every class a password lacks; an accented letter is a letter, not a special."""
    user_data = {**generate_unique_user_data(), "password": password}

    response = await create(staff, user_data)

    assert response.status_code == 422
    requirements = [error["ctx"]["requirement"] for error in response.json()["detail"]]
    assert requirement in requirements
    assert password not in response.text


async def test_signup_rejects_a_short_password(staff: AsyncClient, db_session: AsyncSession):
    response = await create(staff, {**generate_unique_user_data(), "password": "Pa1!xyz"})

    assert response.status_code == 422


@pytest.mark.usefixtures("every_class_required")
async def test_signup_accepts_a_non_latin_password(staff: AsyncClient, db_session: AsyncSession):
    """Character classes are Unicode-aware, so a Cyrillic password has letters of both cases."""
    response = await create(staff, {**generate_unique_user_data(), "password": "Пароль1!"})

    assert response.status_code == 201


@pytest.mark.usefixtures("every_class_required")
async def test_signup_names_every_missing_class_at_once(staff: AsyncClient, db_session: AsyncSession):
    """A password missing several classes reports all of them, not just the first."""
    response = await create(staff, {**generate_unique_user_data(), "password": "password"})

    assert response.status_code == 422
    requirements = {error["ctx"]["requirement"] for error in response.json()["detail"]}
    assert {"uppercase", "digit", "special"} <= requirements


@pytest.mark.parametrize(
    "field, value",
    [
        ("email_verified", True),
        ("google_id", "attacker-google-sub"),
        ("github_id", "attacker-github-id"),
        ("oauth_provider", "google"),
        ("oauth_created_at", "2026-01-01T00:00:00Z"),
        ("oauth_updated_at", "2026-01-01T00:00:00Z"),
    ],
)
async def test_signup_refuses_the_oauth_fields(staff: AsyncClient, db_session: AsyncSession, field: str, value):
    """Signing up as verified would pre-claim the address before its owner uses a provider login."""
    payload = {**generate_unique_user_data(), field: value}

    response = await create(staff, payload)

    assert response.status_code == 422
    stored = await db_session.scalar(select(User).where(User.email == payload["email"]))
    assert stored is None


async def test_signup_leaves_the_address_unverified(staff: AsyncClient, db_session: AsyncSession):
    """Only a provider login or a verification email may mark an address verified."""
    payload = generate_unique_user_data()

    response = await create(staff, payload)

    assert response.status_code == 201
    stored = await db_session.scalar(select(User).where(User.email == payload["email"]))
    assert stored is not None
    assert stored.email_verified is False
    assert stored.google_id is None
    assert stored.oauth_provider is None


@pytest.mark.usefixtures("fresh_login_lockout")
async def test_an_address_typed_in_mixed_case_can_sign_in(staff: AsyncClient):
    """crudauth looks accounts up in lowercase, so signup has to store them that way."""
    signup = await create(
        staff,
        {
            "name": "Mixed Case",
            "username": "mixedcaseuser",
            "email": "Alice@Example.COM",
            "password": "Str1ngst!",
        },
    )
    assert signup.status_code == 201

    login = await staff.post(
        "/api/v1/auth/login",
        data={"username": "Alice@Example.COM", "password": "Str1ngst!"},
    )

    assert login.status_code == 200


async def test_the_same_address_in_another_case_does_not_register_twice(staff: AsyncClient, db_session: AsyncSession):
    """It is a conflict, and the second account is not there."""
    first = await create(
        staff,
        {"name": "First Owner", "username": "firstowner", "email": "owner@example.com", "password": "Str1ngst!"},
    )
    assert first.status_code == 201

    second = await create(
        staff,
        {"name": "Second Owner", "username": "secondowner", "email": "OWNER@Example.com", "password": "Str1ngst!"},
    )

    assert second.status_code == 409
    assert await db_session.scalar(select(User).where(User.username == "secondowner")) is None


LONG = f"{'a' * 60}@{'b' * 60}.{'b' * 60}.{{}}.example.com"
"""Every part of it is short enough. With 59 characters in the gap it is 254 long, which is all the column holds."""


class TestAnAddressTheColumnCannotHold:
    """An email longer than the column is refused before it reaches the database."""

    async def test_an_address_over_the_column_is_refused(self, staff: AsyncClient):
        over_the_column = LONG.format("c" * 60)

        response = await create(staff, {**generate_unique_user_data(), "email": over_the_column})

        assert response.status_code == 422
        assert over_the_column not in response.text

    async def test_the_longest_address_the_column_holds_is_accepted(self, staff: AsyncClient):
        at_the_column = LONG.format("c" * 59)

        signup = {**generate_unique_user_data(), "email": at_the_column}

        response = await create(staff, signup)

        assert response.status_code == 201
        stored = await create(staff, {**signup, "username": f"{signup['username']}2"})
        assert stored.status_code == 409


async def test_a_username_the_checks_missed_is_a_conflict_that_logs_neither_the_hash_nor_the_address(
    staff: AsyncClient, db_session: AsyncSession, monkeypatch, caplog
):
    """The unique constraint refuses it, and the statement's parameters stay out of the log."""
    first = generate_unique_user_data()
    assert (await create(staff, first)).status_code == 201

    async def never_exists(*args, **kwargs):
        return False

    monkeypatch.setattr(crud_users, "exists", never_exists)
    same_username = {**generate_unique_user_data(), "username": first["username"]}

    with caplog.at_level(logging.DEBUG):
        response = await create(staff, same_username)

    await db_session.rollback()
    stored = (await db_session.execute(select(User).where(User.username == first["username"]))).scalar_one()
    logged = "\n".join(
        record.getMessage() + ("".join(traceback.format_exception(*record.exc_info)) if record.exc_info else "")
        for record in caplog.records
    )

    assert response.status_code == 409
    assert response.json()["detail"] == UserExistsError.public_detail
    assert not [record for record in caplog.records if record.levelno >= logging.ERROR]
    assert stored.hashed_password not in logged
    assert "$2b$" not in logged
    assert same_username["email"] not in logged


async def test_a_name_carrying_a_nul_is_refused(staff: AsyncClient, caplog):
    """A NUL encodes, and Postgres then refuses the whole statement that carries it."""
    with caplog.at_level(logging.WARNING):
        response = await create(
            staff,
            {"name": "a\u0000b", "username": "nulname", "email": "nul@example.com", "password": "Password123!"},
        )

    assert response.status_code == 422
    assert "holds a NUL character" in caplog.text
    assert not [record for record in caplog.records if record.levelno >= logging.ERROR]


async def test_a_password_that_is_not_valid_unicode_is_refused(staff: AsyncClient, caplog):
    """A lone surrogate reaches the hash as text nothing can encode."""
    with caplog.at_level(logging.WARNING):
        response = await staff.post(
            USERS,
            content='{"name": "Surrogate", "username": "surrogate", "email": "s@example.com", "password": "Passw0rd!\\ud800"}',
            headers={"Content-Type": "application/json", "Idempotency-Key": str(uuid.uuid4())},
        )

    assert response.status_code == 422
    assert "not valid Unicode" in caplog.text
    assert "Passw0rd" not in caplog.text


async def test_signups_racing_for_one_address_give_one_account(racing_staff: AsyncClient, test_db_engine, caplog):
    """Four at once used to answer 201 and three 500s, since each checked the table before inserting.

    One address and four usernames, so what the losers collide over is the address alone.
    """

    signup = generate_unique_user_data()
    racing = [{**signup, "username": f"{signup['username']}{seat}"} for seat in range(4)]

    with caplog.at_level(logging.DEBUG):
        answers = await asyncio.gather(*(create(racing_staff, seat) for seat in racing))

    sessions = async_sessionmaker(test_db_engine, class_=AsyncSession, expire_on_commit=False)
    async with sessions() as session:
        stored = (await session.execute(select(User).where(User.email == signup["email"]))).scalars().all()

    assert sorted(answer.status_code for answer in answers) == [201, 409, 409, 409]
    assert len(stored) == 1
    assert not [record for record in caplog.records if record.levelno >= logging.ERROR]


async def test_a_signup_that_collides_on_both_credentials_makes_one_account_either_way(
    racing_staff: AsyncClient, test_db_engine
):
    """Two requests with one payload and two operation ids collide over the address and the username at once."""
    signup = generate_unique_user_data()

    answers = await asyncio.gather(*(create(racing_staff, signup) for _ in range(2)))

    assert sorted(answer.status_code for answer in answers) == [201, 409]
    sessions = async_sessionmaker(test_db_engine, class_=AsyncSession, expire_on_commit=False)
    async with sessions() as session:
        stored = (await session.execute(select(User).where(User.email == signup["email"]))).scalars().all()
    assert len(stored) == 1


async def test_signing_up_as_an_address_stored_before_it_was_canonicalised_is_a_conflict(
    staff: AsyncClient, db_session: AsyncSession, caplog
):
    """The lookup canonicalises and the row does not, so only ``ix_user_email_lower`` catches it.

    That index refuses the insert rather than the pre-check, and the answer is still a conflict.
    """

    signup = generate_unique_user_data()
    db_session.add(
        User(
            name="Legacy",
            username=f"legacy{uuid.uuid4().hex[:6]}",
            email=signup["email"].upper(),
            hashed_password="not-a-hash",
        )
    )
    await db_session.commit()

    with caplog.at_level(logging.DEBUG):
        response = await create(staff, signup)

    after = await create(staff, generate_unique_user_data())
    stored = (await db_session.execute(select(User).where(User.email.ilike(signup["email"])))).scalars().all()

    assert response.status_code == 409
    assert after.status_code == 201, "the refused insert left the session unusable"
    assert [row.email for row in stored] == [signup["email"].upper()]
    assert not [record for record in caplog.records if record.levelno >= logging.ERROR]
