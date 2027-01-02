"""Signing up in steps: what each one takes, the codes and their limits, and what the answers must not say."""

import asyncio
import logging
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import uuid4

import pytest
from httpx import AsyncClient, Response
from sqlalchemy import event, func, select, update
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from src.infrastructure.auth.setup import auth
from src.infrastructure.config.settings import EnvironmentOption, settings
from src.infrastructure.handover import drain
from src.modules.s01_identity.contact import codes, senders
from src.modules.s01_identity.contact.constants import (
    CODES_PER_DESTINATION_DAY,
    CODES_PER_DESTINATION_HOUR,
    CODES_PER_SUBJECT,
    MAX_ATTEMPTS,
    Channel,
)
from src.modules.s01_identity.contact.exceptions import ChannelUnavailableError
from src.modules.s01_identity.contact.limits import CODES_SENT_PER_IP, CODES_TRIED_PER_IP
from src.modules.s01_identity.contact.models import DevelopmentMessage, VerificationCode
from src.modules.s01_identity.ledger import LEDGER
from src.modules.s01_identity.signup.models import Signup
from src.modules.s01_identity.signup.routes import NAMES_ASKED_PER_IP
from src.modules.s01_identity.signup.service import forget_the_old
from src.modules.s01_identity.student.models import Student
from src.modules.s01_identity.user.models import User
from tests.fixtures.accounts import reset_signup_budgets
from tests.fixtures.signup import PASSWORD, ask, code_sent_to, confirmed, first_step, register, start
from tests.integration.skeleton.test_students import sign_in

PHONE, OTHER_PHONE, EMAIL = "+962791234567", "+962781234567", "ahmad_11@example.com"
ME, CONTACT = "/api/v1/students/me", "/api/v1/students/me/contact"
STEP_3 = {"name": "أحمد", "grade": 12, "track": "health", "adult": False}


@pytest.fixture(autouse=True)
async def fresh_budgets(fresh_login_lockout: None) -> None:
    await reset_signup_budgets()


def said(answer: Response) -> tuple[int, str | None]:
    return answer.status_code, answer.json().get("code")


async def count(db: AsyncSession, what: Any) -> int:
    return await db.scalar(select(func.count()).select_from(what)) or 0


async def events(db: AsyncSession) -> list[str]:
    return list((await db.scalars(select(LEDGER.outbox.c.event_type).order_by(LEDGER.outbox.c.position))).all())


async def pass_time(db: AsyncSession, **by: float) -> None:
    """Move everything that has a time into the past."""
    ago = timedelta(**by)
    await db.execute(
        update(VerificationCode).values(sent_at=VerificationCode.sent_at - ago, expires_at=VerificationCode.expires_at - ago)
    )
    await db.execute(update(Signup).values(expires_at=Signup.expires_at - ago))
    await db.commit()


async def begin(client: AsyncClient, username: str = "ahmad_11", **more: Any) -> tuple[str, str]:
    """Step 1 with ``PHONE``. The token, and the code that was "sent"."""
    more = {"family_phone": PHONE, **more}
    started = await start(client, username, **more)
    assert started.status_code == 201, started.text

    return started.json()["signup_token"], await code_sent_to(more["family_phone"])


async def confirm(client: AsyncClient, token: str, code: str, operation: Any = None) -> Response:
    return await ask(client, "/confirm", {"signup_token": token, "code": code}, operation)


async def finish(client: AsyncClient, token: str, operation: Any = None, **more: Any) -> Response:
    return await ask(client, "/finish", {"signup_token": token, **STEP_3, **more}, operation)


async def resend(client: AsyncClient, token: str, channel: str = "whatsapp", operation: Any = None) -> Response:
    return await ask(client, "/code", {"signup_token": token, "channel": channel}, operation)


async def change(client: AsyncClient, token: str, operation: Any = None, **to: Any) -> Response:
    return await ask(client, "/contact", {"signup_token": token, **to}, operation)


def another(code: str) -> str:
    return f"{(int(code) + 1) % 10**6:06d}"


# --- the way through --------------------------------------------------------------------------------------------------


async def test_the_whole_way(client: AsyncClient, db_session: AsyncSession):
    started = await start(client, family_phone="079 123 4567", email=" Ahmad_11@Example.com ")
    assert started.status_code == 201
    assert set(started.json()) == {"signup_token", "expires_at", "code"}
    assert set(started.json()["code"]) == {"channel", "expires_at", "resend_at", "codes_left"}
    assert (started.json()["code"]["channel"], started.json()["code"]["codes_left"]) == ("whatsapp", CODES_PER_SUBJECT - 1)
    token = started.json()["signup_token"]

    where = await ask(client, "/open", {"signup_token": token})
    assert (where.json()["family_phone"], where.json()["email"], where.json()["username"]) == (PHONE, EMAIL, "ahmad_11")
    assert where.json()["ready_to_finish"] is False

    done = await confirm(client, token, await code_sent_to(PHONE))
    assert done.status_code == 200
    state = done.json()
    assert (state["family_phone_verified"], state["email_verified"], state["ready_to_finish"]) == (True, False, True)

    finished = await finish(client, token)
    assert finished.status_code == 201
    student = finished.json()
    assert (student["family_phone"], student["family_phone_verified"]) == (PHONE, True)
    assert (student["email"], student["email_verified"], student["adult"]) == (EMAIL, False, False)
    assert await events(db_session) == [
        "SignupStarted",
        "ContactCodeIssued",
        "ContactConfirmed",
        "StudentRegistered",
    ]
    assert await count(db_session, Signup) == 0

    await sign_in(client)
    assert (await client.get(ME)).json() == student


async def test_no_account_exists_before_the_last_step(client: AsyncClient, db_session: AsyncSession):
    """And signing in with it is refused as with a name nobody has."""
    token, code = await begin(client)
    await confirm(client, token, code)

    pending = await client.post("/api/v1/auth/login", data={"username": "ahmad_11", "password": PASSWORD})
    nobody = await client.post("/api/v1/auth/login", data={"username": "nobody_1", "password": PASSWORD})

    assert (pending.status_code, nobody.status_code) == (401, 401)
    assert pending.json()["detail"] == nobody.json()["detail"]
    assert (await count(db_session, User), await count(db_session, Student)) == (0, 0)


async def test_the_last_step_waits_for_a_code(client: AsyncClient, db_session: AsyncSession):
    token, _ = await begin(client)

    assert said(await finish(client, token)) == (409, "contact_not_confirmed")
    assert await count(db_session, User) == 0


async def test_there_is_no_other_way_to_register(client: AsyncClient):
    body = {"username": "ahmad_11", "password": PASSWORD, "name": "أحمد", "grade": 11}

    assert (await client.post("/api/v1/students/", json=body)).status_code in (404, 405)


@pytest.mark.parametrize("field", ["family_phone", "email", "username", "password"])
async def test_step_one_needs_all_four(client: AsyncClient, db_session: AsyncSession, field: str):
    for body in ({**first_step(), field: None}, {k: v for k, v in first_step().items() if k != field}):
        assert (await ask(client, "/", body)).status_code == 422
    assert await count(db_session, Signup) == 0


@pytest.mark.parametrize(
    ("body", "code"),
    [
        ({"family_phone": "065001234"}, "phone_invalid"),
        ({"family_phone": "+966501234567"}, "phone_invalid"),
        ({"family_phone": "call me"}, "phone_invalid"),
        ({"email": "ahmad@"}, "email_invalid"),
        ({"email": "ahmad"}, "email_invalid"),
        ({"email": "a" * 60 + "@" + "b" * 60 + "." + "c" * 60 + "." + "d" * 60 + "." + "e" * 30 + ".com"}, "email_invalid"),
        ({"username": "Ahmad"}, None),
        ({"password": "short77"}, None),
        ({"password": "AHMAD_11"}, None),
        ({"channel": "sms"}, None),
        ({"plan": "Pro"}, None),
    ],
)
async def test_an_invalid_first_step_is_refused(client: AsyncClient, body: dict, code: str | None, db_session: AsyncSession):
    assert said(await start(client, **body)) == (422, code)
    assert await count(db_session, Signup) == 0


@pytest.mark.parametrize(
    "body",
    [
        {"name": None},
        {"name": " "},
        {"name": "a" * 31},
        {"grade": 10},
        {"grade": "11"},
        {"adult": None},
        {"adult": "yes"},
        {"track": " "},
        {"track": None},
        {"track": "نص حر"},
        {"grade": 11},
    ],
)
async def test_an_invalid_last_step_is_refused(client: AsyncClient, body: dict, db_session: AsyncSession):
    token, _ = await confirmed(client)

    assert (await finish(client, token, **body)).status_code == 422
    assert await count(db_session, User) == 0
    assert (await finish(client, token)).status_code == 201


async def test_a_long_address_is_kept_whole(client: AsyncClient):
    email = "a" * 60 + "@" + "b" * 60 + ".example.com"

    assert (await register(client, email=email, channel="email")).json()["email"] == email


# --- the username -----------------------------------------------------------------------------------------------------


async def test_a_taken_username_is_refused_at_once(client: AsyncClient, db_session: AsyncSession):
    async def free() -> bool:
        return bool((await client.post("/api/v1/signups/username", json={"username": "ahmad_11"})).json()["available"])

    assert await free() is True
    await register(client)
    assert await free() is False

    assert said(await start(client, email="other@example.com")) == (409, "username_taken")
    assert await count(db_session, Signup) == 0


async def test_an_unconfirmed_sign_up_holds_no_username(client: AsyncClient):
    """The page was closed: the student starts again with the same name."""
    await begin(client)
    token, code = await begin(client, family_phone=OTHER_PHONE)

    assert (await confirm(client, token, code)).status_code == 200


async def test_a_confirmed_one_holds_it_for_its_hour(client: AsyncClient, db_session: AsyncSession):
    late, late_code = await begin(client, family_phone=OTHER_PHONE)
    token, code = await begin(client)
    await confirm(client, token, code)

    assert said(await start(client, email="other@example.com")) == (409, "username_taken")
    assert said(await confirm(client, late, late_code)) == (409, "username_taken")

    await pass_time(db_session, hours=1)
    token, code = await begin(client, family_phone=OTHER_PHONE)
    assert (await confirm(client, token, code)).status_code == 200
    assert (await finish(client, token)).status_code == 201


async def test_two_with_one_name_confirming_at_once(a_session_per_request: AsyncClient, db_session: AsyncSession):
    client = a_session_per_request
    pair = [await begin(client), await begin(client, family_phone=OTHER_PHONE)]

    answers = await asyncio.gather(*(confirm(client, *one) for one in pair))

    assert sorted(said(answer) for answer in answers) == [(200, None), (409, "username_taken")]


# --- the code ---------------------------------------------------------------------------------------------------------


async def test_a_wrong_code(client: AsyncClient):
    token, code = await begin(client)
    refused = await confirm(client, token, another(code))

    assert said(refused) == (403, "code_wrong")
    assert refused.json()["attempts_left"] == MAX_ATTEMPTS - 1
    assert (await confirm(client, token, code)).status_code == 200


async def test_guesses_run_out_and_a_new_code_helps(client: AsyncClient, db_session: AsyncSession):
    token, code = await begin(client)
    guesses = [await confirm(client, token, another(code)) for _ in range(MAX_ATTEMPTS)]
    assert [guess.json()["attempts_left"] for guess in guesses] == [4, 3, 2, 1, 0]

    assert said(await confirm(client, token, code)) == (409, "code_attempts_used")

    await pass_time(db_session, seconds=settings.SIGNUP_RESEND_SECONDS)
    assert (await resend(client, token)).status_code == 200
    assert (await confirm(client, token, await code_sent_to(PHONE))).status_code == 200


async def test_guesses_sent_at_once_share_no_attempt(a_session_per_request: AsyncClient, db_session: AsyncSession):
    client = a_session_per_request
    token, code = await begin(client)

    answers = await asyncio.gather(*(confirm(client, token, another(code)) for _ in range(12)))

    assert [said(answer)[1] for answer in answers].count("code_wrong") == MAX_ATTEMPTS
    assert await db_session.scalar(select(VerificationCode.attempts)) == MAX_ATTEMPTS
    assert said(await confirm(client, token, code)) == (409, "code_attempts_used")


async def test_a_code_expires(client: AsyncClient, db_session: AsyncSession):
    token, code = await begin(client)
    await pass_time(db_session, seconds=settings.SIGNUP_CODE_LIFETIME_SECONDS)

    assert said(await confirm(client, token, code)) == (409, "code_expired")


async def test_a_used_code_does_nothing_more(client: AsyncClient, db_session: AsyncSession):
    token, code = await begin(client)
    operation = uuid4()
    first = await confirm(client, token, code, operation)

    again = await confirm(client, token, code, operation)
    assert (again.status_code, again.json(), again.headers["Idempotency-Replayed"]) == (200, first.json(), "true")
    assert said(await confirm(client, token, code)) == (409, "code_used")
    assert (await events(db_session)).count("ContactConfirmed") == 1


async def test_a_code_of_another_sign_up_is_wrong(client: AsyncClient):
    """A brother asked at the same time, for the same number."""
    mine, my_code = await begin(client)
    his, his_code = await begin(client, "omar_12")
    if my_code == his_code:
        pytest.skip("one in a million")

    assert said(await confirm(client, mine, his_code)) == (403, "code_wrong")
    assert (await confirm(client, his, his_code)).status_code == 200


async def test_a_new_code_replaces_the_last(client: AsyncClient, db_session: AsyncSession):
    token, old = await begin(client)
    await pass_time(db_session, seconds=settings.SIGNUP_RESEND_SECONDS)
    sent = await resend(client, token)
    new = await code_sent_to(PHONE)

    assert (sent.status_code, sent.json()["codes_left"]) == (200, CODES_PER_SUBJECT - 2)
    if old != new:
        assert said(await confirm(client, token, old)) == (403, "code_wrong")
    assert (await confirm(client, token, new)).status_code == 200


async def test_arabic_digits_are_read(client: AsyncClient):
    token, code = await begin(client)

    assert (await confirm(client, token, f" {code.translate(str.maketrans('0123456789', '٠١٢٣٤٥٦٧٨٩'))} ")).status_code == 200


@pytest.mark.parametrize("code", ["12345", "1234567", "abcdef", ""])
async def test_what_is_not_six_digits_costs_no_attempt(client: AsyncClient, code: str, db_session: AsyncSession):
    token, _ = await begin(client)

    assert (await confirm(client, token, code)).status_code == 422
    assert await db_session.scalar(select(VerificationCode.attempts)) == 0


# --- the limits -------------------------------------------------------------------------------------------------------


async def test_another_code_has_to_wait(client: AsyncClient):
    token, code = await begin(client)
    refused = await resend(client, token)

    assert said(refused) == (429, "resend_too_soon")
    assert 1 <= refused.json()["retry_after"] <= settings.SIGNUP_RESEND_SECONDS
    assert refused.headers["Retry-After"] == str(refused.json()["retry_after"])
    assert (await confirm(client, token, code)).status_code == 200


async def test_resends_at_once_send_one(a_session_per_request: AsyncClient, db_session: AsyncSession):
    token, _ = await begin(a_session_per_request)
    await pass_time(db_session, seconds=settings.SIGNUP_RESEND_SECONDS)

    answers = await asyncio.gather(*(resend(a_session_per_request, token) for _ in range(5)))

    assert sorted(answer.status_code for answer in answers) == [200, 429, 429, 429, 429]


async def test_a_sign_up_gets_so_many_codes_over_both_channels(client: AsyncClient, db_session: AsyncSession):
    token, _ = await begin(client)
    for n in range(CODES_PER_SUBJECT - 1):
        await pass_time(db_session, seconds=settings.SIGNUP_RESEND_SECONDS)
        assert (await resend(client, token, ("email", "whatsapp")[n % 2])).status_code == 200
    await pass_time(db_session, seconds=settings.SIGNUP_RESEND_SECONDS)

    refused = await resend(client, token)

    assert said(refused) == (429, "too_many_codes")
    assert 0 < refused.json()["retry_after"] < 3600


async def test_a_number_gets_so_many_codes_whoever_asks(client: AsyncClient, db_session: AsyncSession):
    """New sign-ups do not get round it, and a sign-up that is refused leaves nothing."""
    for n in range(CODES_PER_DESTINATION_HOUR):
        await begin(client, f"student_{n}")
    held = await count(db_session, Signup)

    refused = await start(client, "one_more", family_phone="0791234567")
    assert said(refused) == (429, "too_many_codes")
    assert await count(db_session, Signup) == held
    assert (await start(client, "one_more", family_phone=OTHER_PHONE)).status_code == 201

    for n in range(CODES_PER_DESTINATION_HOUR, CODES_PER_DESTINATION_DAY):
        await pass_time(db_session, hours=1)
        await begin(client, f"student_{n}")
    await pass_time(db_session, hours=1)
    assert said(await start(client, "tomorrow", family_phone=PHONE)) == (429, "too_many_codes")
    await pass_time(db_session, days=1)
    assert (await start(client, "tomorrow", family_phone=PHONE)).status_code == 201


async def test_one_internet_address_sends_so_many(client: AsyncClient):
    answers = [await resend(client, "not a token") for _ in range(CODES_SENT_PER_IP.times + 1)]

    assert {answer.status_code for answer in answers[:-1]} == {404}
    assert answers[-1].status_code == 429
    assert int(answers[-1].headers["Retry-After"]) > 0
    assert (await start(client)).status_code == 429


async def test_one_internet_address_guesses_and_asks_so_much(client: AsyncClient, monkeypatch: pytest.MonkeyPatch):
    # The throttle on every path is another limit, a hundred a minute, and comes first in a test this fast.
    monkeypatch.setattr(settings, "RATE_LIMITER_ENABLED", False)
    guesses = [await confirm(client, "not a token", "123456") for _ in range(CODES_TRIED_PER_IP.times + 1)]
    asked = [
        await client.post("/api/v1/signups/username", json={"username": "ahmad_11"})
        for _ in range(NAMES_ASKED_PER_IP.times + 1)
    ]

    for answers, allowed in ((guesses, 404), (asked, 200)):
        assert {answer.status_code for answer in answers[:-1]} == {allowed}
        assert answers[-1].status_code == 429


# --- changing the number ----------------------------------------------------------------------------------------------


async def test_the_number_is_changed_before_it_is_confirmed(client: AsyncClient, db_session: AsyncSession):
    token, old = await begin(client)
    sent = await change(client, token, family_phone="0781234567")
    new = await code_sent_to(OTHER_PHONE)

    assert (sent.status_code, sent.json()["channel"]) == (200, "whatsapp")
    if old != new:
        assert said(await confirm(client, token, old)) == (403, "code_wrong")
    assert (await confirm(client, token, new)).status_code == 200
    assert (await finish(client, token)).json()["family_phone"] == OTHER_PHONE
    assert "SignupContactChanged" in await events(db_session)


async def test_a_code_sent_to_the_old_number_never_confirms_the_new_one(client: AsyncClient, db_session: AsyncSession):
    """Even if it were the last one sent."""
    token, code = await begin(client)
    await db_session.execute(update(Signup).values(family_phone=OTHER_PHONE))
    await db_session.commit()

    assert said(await confirm(client, token, code)) == (409, "code_expired")


async def test_a_confirmed_number_is_not_changed_here(client: AsyncClient):
    token, code = await begin(client)
    await confirm(client, token, code)

    assert said(await change(client, token, family_phone=OTHER_PHONE)) == (409, "contact_already_confirmed")
    assert said(await resend(client, token)) == (409, "contact_already_confirmed")
    assert (await change(client, token, email="new@example.com")).status_code == 200


async def test_a_change_that_cannot_send_changes_nothing(client: AsyncClient):
    token, code = await begin(client)

    refused = await change(client, token, email="new@example.com", channel="whatsapp")

    assert said(refused) == (429, "resend_too_soon")
    assert (await ask(client, "/open", {"signup_token": token})).json()["email"] == EMAIL
    assert (await confirm(client, token, code)).status_code == 200


async def test_a_change_needs_something_to_change(client: AsyncClient):
    token, _ = await begin(client)

    assert (await change(client, token)).status_code == 422
    assert said(await change(client, token, family_phone="1234")) == (422, "phone_invalid")


# --- what a code proves, and what the settings ask for ------------------------------------------------------------------


async def test_a_code_by_email_confirms_the_email_and_not_the_number(client: AsyncClient, db_session: AsyncSession):
    student = (await register(client, channel="email")).json()

    assert (student["email_verified"], student["family_phone_verified"]) == (True, False)
    assert (await db_session.execute(select(User.email, User.email_verified))).one() == (EMAIL, True)


async def test_an_email_nobody_confirmed_is_no_way_in(client: AsyncClient, db_session: AsyncSession):
    await register(client)

    assert await db_session.scalar(select(User.email)) is None
    answer = await client.post("/api/v1/auth/login", data={"username": EMAIL, "password": PASSWORD})
    assert answer.status_code == 401


@pytest.mark.parametrize(
    ("rule", "by_phone", "by_email"), [("either", True, True), ("phone", True, False), ("both", False, False)]
)
async def test_the_setting_says_what_has_to_be_confirmed(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch, rule: str, by_phone: bool, by_email: bool
):
    monkeypatch.setattr(settings, "SIGNUP_CONFIRMATION", rule)
    for name, channel, enough in (("ahmad_11", "whatsapp", by_phone), ("omar_12", "email", by_email)):
        token, state = await confirmed(client, name, channel=channel)
        assert state.json()["ready_to_finish"] is enough
        if not enough:
            assert said(await finish(client, token)) == (409, "contact_not_confirmed")
            other = "email" if channel == "whatsapp" else "whatsapp"
            assert (await resend(client, token, other)).status_code == 200
            where = (await ask(client, "/open", {"signup_token": token})).json()
            code = await code_sent_to(where["email" if other == "email" else "family_phone"])
            assert (await confirm(client, token, code)).json()["ready_to_finish"] is True
        assert (await finish(client, token)).status_code == 201


# --- one number, several students -------------------------------------------------------------------------------------


async def test_siblings_share_a_number_and_no_answer_shows_it(client: AsyncClient):
    alone = await register(client, "ahmad_11", family_phone=PHONE)
    shared = await register(client, "omar_12", family_phone="0791234567", name="عمر")

    assert (alone.status_code, shared.status_code) == (201, 201)
    assert (alone.json()["family_phone"], shared.json()["family_phone"]) == (PHONE, PHONE)
    assert set(alone.json()) == set(shared.json())
    assert alone.json()["id"] != shared.json()["id"]
    assert "ahmad" not in shared.text


async def test_a_number_is_full_and_only_its_holder_hears_it(client: AsyncClient, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(settings, "SIGNUP_ACCOUNTS_PER_PHONE", 2)
    for name in ("ahmad_11", "omar_12"):
        assert (await register(client, name, family_phone=PHONE)).status_code == 201

    token, code = await begin(client, "sara_10")
    assert said(await confirm(client, token, another(code))) == (403, "code_wrong")
    assert said(await confirm(client, token, code)) == (409, "phone_limit_reached")

    assert (await change(client, token, family_phone=OTHER_PHONE)).status_code == 200
    assert (await confirm(client, token, await code_sent_to(OTHER_PHONE))).status_code == 200


async def test_the_last_place_goes_to_one(
    a_session_per_request: AsyncClient, monkeypatch: pytest.MonkeyPatch, db_session: AsyncSession
):
    monkeypatch.setattr(settings, "SIGNUP_ACCOUNTS_PER_PHONE", 1)
    client = a_session_per_request
    tokens = [(await confirmed(client, name, family_phone=PHONE))[0] for name in ("ahmad_11", "omar_12", "sara_10")]

    answers = await asyncio.gather(*(finish(client, token) for token in tokens))

    assert sorted(said(answer) for answer in answers) == [(201, None)] + [(409, "phone_limit_reached")] * 2
    assert await count(db_session, Student) == 1


async def test_who_only_claims_a_number_takes_no_place_on_it(client: AsyncClient, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(settings, "SIGNUP_ACCOUNTS_PER_PHONE", 1)
    for name in ("stranger_1", "stranger_2"):
        assert (await register(client, name, family_phone=PHONE, channel="email")).status_code == 201

    assert (await register(client, family_phone=PHONE)).status_code == 201


# --- what the answers must not say ------------------------------------------------------------------------------------


@pytest.fixture
async def statements(test_db_engine: AsyncEngine) -> AsyncIterator[list[str]]:
    """Every statement that reaches the database."""
    seen: list[str] = []

    def note(_connection: Any, _cursor: Any, statement: str, *_: Any) -> None:
        seen.append(statement)

    event.listen(test_db_engine.sync_engine, "before_cursor_execute", note)
    yield seen
    event.remove(test_db_engine.sync_engine, "before_cursor_execute", note)


async def test_a_known_phone_or_email_changes_neither_the_answer_nor_the_work(client: AsyncClient, statements: list[str]):
    """The same statements in the same order: there is nothing for a clock to see either."""
    await register(client, "known_1", family_phone=PHONE, email=EMAIL, channel="email")
    await register(client, "known_2", family_phone=PHONE)

    async def seen(username: str, **more: Any) -> tuple[Any, ...]:
        await drain()
        statements.clear()
        answer = await start(client, username, **more)
        work = [one for one in statements if "development_message" not in one]
        body = answer.json()

        return answer.status_code, sorted(body), sorted(body["code"]), body["code"]["codes_left"], work

    new = await seen("new_1", family_phone=OTHER_PHONE, email="new_1@example.com")
    assert await seen("new_2", family_phone=PHONE, email="new_2@example.com") == new
    assert await seen("new_3", family_phone="+962771234567", email=EMAIL) == new
    by_email = await seen("new_4", family_phone="+962771234568", email="new_4@example.com", channel="email")
    assert await seen("new_5", family_phone="+962771234569", email=EMAIL, channel="email") == by_email


async def test_only_the_holder_of_an_email_hears_that_it_is_used(client: AsyncClient):
    await register(client, "omar_12", email=EMAIL, channel="email")

    token = (await start(client, family_phone=PHONE, email=EMAIL, channel="email")).json()["signup_token"]
    code = await code_sent_to(EMAIL)
    assert said(await confirm(client, token, another(code))) == (403, "code_wrong")
    assert said(await confirm(client, token, code)) == (409, "email_in_use")

    assert (await change(client, token, email="mine@example.com")).status_code == 200
    assert (await confirm(client, token, await code_sent_to("mine@example.com"))).status_code == 200


async def test_an_email_somebody_else_claimed_is_still_its_owners(client: AsyncClient):
    """A stranger who signs up with it, and cannot confirm it, does not keep the owner out."""
    assert (await register(client, "stranger_1", email=EMAIL)).status_code == 201

    owner = await register(client, email=EMAIL, channel="email")

    assert (owner.status_code, owner.json()["email_verified"]) == (201, True)


async def test_a_token_that_is_not_ours_a_finished_one_and_an_old_one_look_alike(client: AsyncClient, db_session: AsyncSession):
    finished, _ = await confirmed(client)
    assert (await finish(client, finished)).status_code == 201
    old, _ = await begin(client, "omar_12")
    await pass_time(db_session, hours=1)

    for token in ("bm90IG91cnM=", finished, old):
        for answer in (
            await ask(client, "/open", {"signup_token": token}),
            await confirm(client, token, "123456"),
            await resend(client, token),
            await change(client, token, family_phone=OTHER_PHONE),
            await finish(client, token),
        ):
            assert said(answer) == (404, "signup_not_found")


class _Heard(logging.Handler):
    def __init__(self) -> None:
        super().__init__(logging.DEBUG)
        self.lines: list[str] = []

    def emit(self, record: logging.LogRecord) -> None:
        self.lines.append(logging.Formatter().format(record))


async def test_no_log_line_and_no_stored_answer_holds_a_code_or_an_address(
    client: AsyncClient, db_session: AsyncSession, monkeypatch: pytest.MonkeyPatch
):
    """With a sender that is not the development one, and also when it fails and quotes what it was given."""
    given: list[senders.CodeMessage] = []

    class Failing(senders.CodeSender):
        def ready(self) -> bool:
            return True

        async def send(self, message: senders.CodeMessage) -> None:
            given.append(message)
            raise RuntimeError(f"cannot reach {message.destination} with {message.code}")

    monkeypatch.setattr(senders, "sender_for", lambda channel: Failing())
    monkeypatch.setattr(codes, "sender_for", lambda channel: Failing())
    heard, root = _Heard(), logging.getLogger()
    before = root.level
    root.addHandler(heard)
    root.setLevel(logging.DEBUG)
    try:
        started = await start(client, family_phone="0791234567")
        await drain()
        token, message = started.json()["signup_token"], given[0]
        await confirm(client, token, another(message.code))
        await confirm(client, token, message.code)
        await change(client, token, email="broken@")
        await resend(client, token, "email")
        await drain()
        finished = await finish(client, token)
    finally:
        root.removeHandler(heard)
        root.setLevel(before)

    assert (started.status_code, finished.status_code, len(given)) == (201, 201, 2)
    logged = "\n".join(heard.lines)
    assert "RuntimeError" in logged
    operations = str((await db_session.execute(select(LEDGER.operations))).all())
    secrets = [PHONE, "0791234567", "791234567", EMAIL, "broken@", PASSWORD, token]
    for secret in [*secrets, *(f"with {one.code}" for one in given)]:
        assert secret not in logged
        assert secret not in operations
    assert message.code not in repr(message) and PHONE not in repr(message)


async def test_what_is_stored_of_a_code_does_not_give_it_away(client: AsyncClient, db_session: AsyncSession):
    _, code = await begin(client)
    row = (await db_session.execute(select(VerificationCode.__table__))).one()

    assert code not in {str(value) for value in row}
    assert PHONE not in str(row)
    assert (len(row.code_digest), len(row.destination_digest)) == (64, 64)


# --- sending ----------------------------------------------------------------------------------------------------------


async def test_a_channel_without_a_provider_is_refused_and_leaves_nothing(
    client: AsyncClient, db_session: AsyncSession, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.setattr(settings, "SIGNUP_WHATSAPP_SENDER", "provider")

    assert said(await start(client)) == (503, "channel_unavailable")
    assert (await count(db_session, Signup), await count(db_session, VerificationCode)) == (0, 0)
    assert (await start(client, channel="email")).status_code == 201


@pytest.mark.parametrize("environment", [EnvironmentOption.STAGING, EnvironmentOption.PRODUCTION])
async def test_the_development_sender_works_nowhere_else(
    client: AsyncClient, db_session: AsyncSession, monkeypatch: pytest.MonkeyPatch, environment: EnvironmentOption
):
    monkeypatch.setattr(settings, "ENVIRONMENT", environment)

    assert said(await start(client)) == (503, "channel_unavailable")
    with pytest.raises(ChannelUnavailableError):
        await senders.DevelopmentSender().send(senders.CodeMessage(Channel.EMAIL, EMAIL, "123456"))
    with pytest.raises(ChannelUnavailableError):
        await senders.last_development_code(EMAIL)
    assert await count(db_session, DevelopmentMessage) == 0


# --- the operation id -------------------------------------------------------------------------------------------------


async def test_a_repeated_start_sends_one_code_and_gives_the_same_token(client: AsyncClient, db_session: AsyncSession):
    operation = uuid4()
    first = await start(client, operation=operation)
    again = await start(client, operation=operation)
    other = await start(client, "omar_12", operation=operation)
    await drain()

    assert (again.status_code, again.json()) == (201, first.json())
    assert again.headers["Idempotency-Replayed"] == "true"
    assert said(other) == (409, "operation_id_conflict")
    assert (await count(db_session, Signup), await count(db_session, DevelopmentMessage)) == (1, 1)


async def test_a_repeated_finish_returns_the_same_student(client: AsyncClient, db_session: AsyncSession):
    token, _ = await confirmed(client)
    operation = uuid4()
    first = await finish(client, token, operation)
    again = await finish(client, token, operation)

    assert (again.status_code, again.json()) == (201, first.json())
    assert again.headers["Idempotency-Replayed"] == "true"
    assert said(await finish(client, token, operation, track="stem")) == (409, "operation_id_conflict")
    assert await count(db_session, Student) == 1


async def test_one_finish_sent_at_once_makes_one_account(a_session_per_request: AsyncClient, db_session: AsyncSession):
    client = a_session_per_request
    token, _ = await confirmed(client)
    operation = uuid4()

    same = await asyncio.gather(
        *(finish(client, token, operation) for _ in range(3)), *(finish(client, token) for _ in range(3))
    )

    assert {answer.status_code for answer in same} <= {201, 404}
    assert len({answer.json()["id"] for answer in same if answer.status_code == 201}) == 1
    assert (await count(db_session, Student), await count(db_session, User)) == (1, 1)


@pytest.mark.parametrize("path", ["/", "/code", "/contact", "/confirm", "/finish"])
async def test_every_step_needs_an_operation_id(client: AsyncClient, path: str):
    bodies: dict[str, dict[str, Any]] = {
        "/": first_step(),
        "/code": {"signup_token": "x", "channel": "email"},
        "/contact": {"signup_token": "x", "email": EMAIL},
        "/confirm": {"signup_token": "x", "code": "123456"},
        "/finish": {"signup_token": "x", **STEP_3},
    }

    assert said(await client.post(f"/api/v1/signups{path}", json=bodies[path])) == (400, "operation_id_required")
    assert said(await ask(client, path, bodies[path], "1")) == (400, "operation_id_invalid")


# --- afterwards -------------------------------------------------------------------------------------------------------


async def later(client: AsyncClient, csrf: str, path: str, body: dict[str, Any]) -> Response:
    headers = {"X-CSRF-Token": csrf, "Idempotency-Key": str(uuid4())}

    return await client.post(f"{CONTACT}{path}", json=body, headers=headers)


async def test_the_email_is_confirmed_later_and_becomes_a_way_to_recover(client: AsyncClient, db_session: AsyncSession):
    await register(client)
    csrf = await sign_in(client)

    assert (await later(client, csrf, "/code", {"channel": "email"})).status_code == 200
    code = await code_sent_to(EMAIL)
    assert said(await later(client, csrf, "/confirm", {"code": another(code)})) == (403, "code_wrong")
    done = await later(client, csrf, "/confirm", {"code": code})

    assert (done.status_code, done.json()) == (200, {"family_phone_verified": True, "email_verified": True})
    assert (await client.get(ME)).json()["email_verified"] is True
    assert (await db_session.execute(select(User.email, User.email_verified))).one() == (EMAIL, True)
    assert (await db_session.execute(select(Student.unverified_email))).one() == (None,)
    assert said(await later(client, csrf, "/confirm", {"code": code})) == (409, "code_used")
    for channel in ("email", "whatsapp"):
        assert said(await later(client, csrf, "/code", {"channel": channel})) == (409, "contact_already_confirmed")


async def test_the_number_is_confirmed_later_and_the_cap_holds(client: AsyncClient, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(settings, "SIGNUP_ACCOUNTS_PER_PHONE", 1)
    await register(client, "omar_12", family_phone=PHONE, channel="email")
    await register(client, family_phone=PHONE, channel="email")
    answers = []
    for name in ("omar_12", "ahmad_11"):
        client.cookies.clear()
        csrf = await sign_in(client, name)
        await later(client, csrf, "/code", {"channel": "whatsapp"})
        answers.append(said(await later(client, csrf, "/confirm", {"code": await code_sent_to(PHONE)})))

    assert answers == [(200, None), (409, "phone_limit_reached")]


async def test_an_email_that_is_anothers_by_now_is_refused_later(client: AsyncClient):
    await register(client)
    await register(client, "omar_12", email=EMAIL, channel="email")
    csrf = await sign_in(client)
    await later(client, csrf, "/code", {"channel": "email"})

    refused = await later(client, csrf, "/confirm", {"code": await code_sent_to(EMAIL)})

    assert said(refused) == (409, "email_in_use")


async def test_confirming_later_needs_a_session_and_its_token(client: AsyncClient):
    assert (await later(client, "", "/code", {"channel": "email"})).status_code == 401
    await register(client)
    await sign_in(client)
    assert (await later(client, "", "/code", {"channel": "email"})).status_code == 403


async def test_a_confirmed_change_of_address_through_the_base_is_kept_too(client: AsyncClient, db_session: AsyncSession):
    """The link in the new mailbox confirms it: the one given at sign-up is forgotten."""
    await register(client)
    await sign_in(client)
    assert auth.emails is not None
    account = await db_session.scalar(select(User))
    token = auth.emails._mint_token("change_email", account, 1, new_email="new@example.com")

    changed = await client.post("/api/v1/auth/email/change-confirm", json={"token": token})

    assert changed.status_code == 200, changed.text
    assert (await client.get(ME)).status_code == 401
    student = (await db_session.execute(select(Student.unverified_email, Student.email_verified_at))).one()
    assert (student.unverified_email, student.email_verified_at is not None) == (None, True)


async def test_what_nobody_finished_is_deleted(client: AsyncClient, db_session: AsyncSession, test_db_engine: AsyncEngine):
    await begin(client)
    now = datetime.now(UTC)
    sessions = async_sessionmaker(test_db_engine, class_=AsyncSession, expire_on_commit=False)

    assert await forget_the_old(sessions, now) == 0
    assert await forget_the_old(sessions, now + timedelta(hours=1, minutes=1)) == 1
    # The code outlives it: it still counts against the number's limit.
    assert await count(db_session, VerificationCode) == 1
    await forget_the_old(sessions, now + timedelta(days=1, minutes=1))
    assert (await count(db_session, VerificationCode), await count(db_session, DevelopmentMessage)) == (0, 0)
