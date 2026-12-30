"""Consent over HTTP: the link, the guardian's answer, an adult's own, and withdrawal (D246)."""

import asyncio
from datetime import UTC, date, datetime, timedelta
from uuid import UUID, uuid4

import pytest
from httpx import AsyncClient, Response
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from src.modules.s01_identity.consent.constants import CONSENT_TEXTS, TEXT_VERSION, ConsentKind
from src.modules.s01_identity.consent.models import Consent, ConsentLink
from src.modules.s01_identity.consent.service import age_on, has_consent
from src.modules.s01_identity.ledger import LEDGER
from src.modules.s04_entitlements.catalogue import Plan
from tests.integration.entitlements.helpers import events, hold, said, send
from tests.integration.skeleton.test_students import register, sign_in

MINE = "/api/v1/students/me/consent"
PUBLIC = "/api/v1/consents"
ADULT = {"birth_date": "2000-01-01", "text_version": TEXT_VERSION, "agreed": True}

pytestmark = pytest.mark.usefixtures("fresh_login_lockout")


class Family:
    """A student signed in, and a guardian who has nothing but links."""

    def __init__(self, client: AsyncClient, student_id: str, csrf: str) -> None:
        self.client, self.id, self.csrf = client, UUID(student_id), csrf

    async def student(self, path: str = "", body=None, operation: UUID | None = None) -> Response:
        return await send(self.client, f"{MINE}{path}", body, self.csrf, operation)

    async def token(self) -> str:
        created = await self.student("/link")
        assert created.status_code == 201, created.text
        return str(created.json()["link"].split("#")[1])

    async def guardian(self, path: str, body, operation: UUID | None = None) -> Response:
        """From another phone: no cookies."""
        async with AsyncClient(transport=self.client._transport, base_url="http://test") as phone:
            return await send(phone, f"{PUBLIC}{path}", body, operation=operation)

    async def consent(self, token: str, operation: UUID | None = None, **change) -> Response:
        return await self.guardian("/", {"token": token, "text_version": TEXT_VERSION, "agreed": True, **change}, operation)

    async def status(self) -> dict:
        return dict((await self.client.get(MINE)).json())


@pytest.fixture
async def family(client: AsyncClient) -> Family:
    student_id = (await register(client)).json()["id"]
    return Family(client, student_id, await sign_in(client))


async def test_the_guardians_way_from_link_to_withdrawal(family: Family, db_session: AsyncSession):
    await hold(db_session, family.id, Plan.BASIC)
    assert (await family.status())["in_force"] is False
    created = (await family.student("/link")).json()
    address, token = created["link"].split("#")
    assert address == "http://localhost:3000/consent"

    page = await family.guardian("/open", {"token": token})
    assert page.status_code == 200
    assert page.json() == {
        "student_name": "أحمد",
        "text": CONSENT_TEXTS[ConsentKind.GUARDIAN],
        "text_version": TEXT_VERSION,
        "expires_at": created["expires_at"],
    }

    given = await family.consent(token)
    assert given.status_code == 201
    status = await family.status()
    assert (status["in_force"], status["consent"]["kind"]) == (True, "guardian")
    assert (status["consent"]["given_at"], status["consent"]["text"]) == (given.json()["given_at"], page.json()["text"])
    assert (await family.client.get("/api/v1/entitlements/me")).json()["features"][0]["open"] is True

    keep = given.json()["withdrawal_link"]
    assert keep.startswith("http://localhost:3000/consent/withdraw#")
    withdrawn = await family.guardian("/withdraw", {"token": keep.split("#")[1]})
    assert withdrawn.status_code == 200

    status = await family.status()
    assert (status["in_force"], status["consent"]["withdrawn_by"]) == (False, "guardian")
    mine = (await family.client.get("/api/v1/entitlements/me")).json()
    assert (mine["current"]["plan"], mine["features"][0]["locked_by"]) == ("basic", "consent_required")
    assert [event for event, _, _ in await events(db_session, LEDGER)] == [
        "SignupStarted",
        "ContactCodeIssued",
        "ContactConfirmed",
        "StudentRegistered",
        "ConsentLinkCreated",
        "ConsentGiven",
        "ConsentWithdrawn",
    ]


async def test_a_link_works_once(family: Family):
    token = await family.token()
    await family.guardian("/open", {"token": token})
    await family.guardian("/open", {"token": token})

    assert (await family.consent(token)).status_code == 201
    assert said(await family.consent(token)) == (409, "consent_link_used")
    assert said(await family.guardian("/open", {"token": token})) == (409, "consent_link_used")
    assert said(await family.student("/link")) == (409, "consent_already_given")


async def test_a_link_expires(family: Family, db_session: AsyncSession):
    token = await family.token()
    lifetime = (await db_session.scalar(select(ConsentLink.expires_at))) - datetime.now(UTC)
    assert timedelta(hours=23) < lifetime <= timedelta(hours=24)
    await db_session.execute(update(ConsentLink).values(expires_at=datetime.now(UTC) - timedelta(seconds=1)))
    await db_session.commit()

    assert said(await family.guardian("/open", {"token": token})) == (404, "consent_link_expired")
    assert said(await family.consent(token)) == (404, "consent_link_expired")
    assert not await has_consent(db_session, family.id)


async def test_a_token_that_was_not_signed_here_for_this(family: Family):
    token = await family.token()
    withdrawal = (await family.consent(await family.token())).json()["withdrawal_link"].split("#")[1]
    changed = ("B" if token[0] == "A" else "A") + token[1:]

    for bad in (changed, token[:-4], token + "AAAA", "x", "ل", "=" * 8, withdrawal):
        assert said(await family.guardian("/open", {"token": bad})) == (404, "consent_link_invalid"), bad
    assert said(await family.guardian("/withdraw", {"token": token})) == (404, "consent_link_invalid")
    assert (await family.guardian("/open", {"token": "x" * 201})).status_code == 422


async def test_a_link_from_before_a_withdrawal_cannot_undo_it(family: Family):
    first, second = await family.token(), await family.token()
    await family.consent(first)
    await family.student("/withdraw")

    assert said(await family.consent(second)) == (404, "consent_link_expired")
    assert (await family.consent(await family.token())).status_code == 201


async def test_an_old_withdrawal_link_does_not_touch_a_later_consent(family: Family):
    old = (await family.consent(await family.token())).json()["withdrawal_link"].split("#")[1]
    await family.guardian("/withdraw", {"token": old})
    await family.consent(await family.token())

    assert said(await family.guardian("/withdraw", {"token": old})) == (404, "no_consent")
    assert (await family.status())["in_force"] is True


async def test_agreeing_is_to_the_text_that_was_read(family: Family):
    token = await family.token()

    assert said(await family.consent(token, text_version="older")) == (409, "consent_text_changed")
    assert (await family.consent(token, agreed=False)).status_code == 422
    assert (await family.consent(token)).status_code == 201


async def test_retries_get_the_first_answer_and_no_secret_is_stored(family: Family, db_session: AsyncSession):
    link, give = uuid4(), uuid4()
    first, second = await family.student("/link", operation=link), await family.student("/link", operation=link)
    assert first.json() == second.json()
    token = first.json()["link"].split("#")[1]

    given, again = await family.consent(token, give), await family.consent(token, give)
    assert given.json() == again.json()
    assert again.headers["Idempotency-Replayed"] == "true"

    stored = str((await db_session.scalars(select(LEDGER.operations.c.response))).all())
    assert token not in stored
    assert given.json()["withdrawal_link"].split("#")[1] not in stored


async def test_two_guardians_at_the_same_moment(a_session_per_request: AsyncClient, db_session: AsyncSession):
    student_id = (await register(a_session_per_request)).json()["id"]
    family = Family(a_session_per_request, student_id, await sign_in(a_session_per_request))
    one, other = await family.token(), await family.token()

    answers = await asyncio.gather(*(family.consent(token) for token in (one, one, other, other)))

    assert sorted(answer.status_code for answer in answers)[0] == 201
    assert sum(answer.status_code == 201 for answer in answers) == 1
    assert all(answer.status_code < 500 for answer in answers)
    assert await db_session.scalar(select(func.count()).select_from(Consent)) == 1


async def test_a_guardian_on_the_students_own_phone(family: Family):
    """The student is signed in there. The guardian's page knows nothing of it and sends no CSRF token."""
    token = await family.token()
    asked = {"token": token, "text_version": TEXT_VERSION, "agreed": True}

    opened = await family.client.post(f"{PUBLIC}/open", json={"token": token})
    given = await send(family.client, f"{PUBLIC}/", asked)

    assert (opened.status_code, given.status_code) == (200, 201)


async def test_an_adult_consents_alone(family: Family, db_session: AsyncSession):
    given = await family.student("", ADULT)

    assert (given.status_code, given.json()["kind"], given.json()["text"]) == (201, "self", CONSENT_TEXTS[ConsentKind.SELF])
    assert "birth_date" not in given.json()
    assert await db_session.scalar(select(Consent.birth_date)) == date(2000, 1, 1)
    assert said(await family.student("", ADULT)) == (409, "consent_already_given")
    assert (await family.student("/withdraw")).status_code == 200
    assert (await family.status())["consent"]["withdrawn_by"] == "student"
    assert said(await family.student("/withdraw")) == (404, "no_consent")


async def test_a_minor_cannot_consent_alone(family: Family, db_session: AsyncSession):
    young = (datetime.now(UTC) - timedelta(days=17 * 365)).date().isoformat()

    assert said(await family.student("", {**ADULT, "birth_date": young})) == (403, "guardian_consent_required")
    assert said(await family.student("", {**ADULT, "text_version": "older"})) == (409, "consent_text_changed")
    assert await db_session.scalar(select(func.count()).select_from(Consent)) == 0


@pytest.mark.parametrize(
    ("day", "born", "age"),
    [
        (date(2026, 12, 29), date(2008, 12, 29), 18),
        (date(2026, 12, 28), date(2008, 12, 29), 17),
        (date(2026, 2, 28), date(2008, 2, 29), 17),
        (date(2026, 3, 1), date(2008, 2, 29), 18),
    ],
)
def test_the_day_a_student_turns_18(day: date, born: date, age: int):
    assert age_on(day, born) == age


async def test_the_students_side_needs_a_session(client: AsyncClient):
    assert (await client.get(MINE)).status_code == 401
    for path, body in (("/link", None), ("", ADULT), ("/withdraw", None)):
        assert (await send(client, f"{MINE}{path}", body)).status_code == 401


async def test_the_guardians_side_needs_an_operation_id(family: Family):
    token = await family.token()
    async with AsyncClient(transport=family.client._transport, base_url="http://test") as phone:
        for path, body in (
            ("/", {"token": token, "text_version": TEXT_VERSION, "agreed": True}),
            ("/withdraw", {"token": token}),
        ):
            assert said(await phone.post(f"{PUBLIC}{path}", json=body)) == (400, "operation_id_required")
