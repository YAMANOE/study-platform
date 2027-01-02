"""Recovering an account without any message sent: the student's own code, and a person who checks (D157 to D159, D165)."""

import asyncio
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import uuid4

import pytest
from httpx import AsyncClient, Response
from sqlalchemy import func, select, text, update
from sqlalchemy.ext.asyncio import AsyncSession

from src.infrastructure.auth.setup import auth
from src.infrastructure.permissions import all_permissions
from src.modules.s01_identity.ledger import LEDGER
from src.modules.s01_identity.recovery.models import RecoveryCode, RecoveryDecision, RecoveryRequest
from src.modules.s01_identity.role.models import Role, RolePermission, UserRole
from src.modules.s01_identity.user.models import User
from tests.fixtures.accounts import reset_recovery_budgets
from tests.integration.auth.test_email_flows import delivered
from tests.integration.entitlements.helpers import events, said
from tests.integration.identity.helpers import CODE, ME, Browser, signed_in
from tests.integration.skeleton.test_students import PASSWORD, register

RECOVERY = "/api/v1/recovery"
REQUESTS = f"{RECOVERY}/requests"
NEW = "a new password"

__all__ = ["delivered"]
pytestmark = pytest.mark.usefixtures("fresh_login_lockout")


@pytest.fixture(autouse=True)
async def fresh_budgets() -> None:
    """Both are counted by address in this process, and every test comes from the same one."""
    limiter = auth.rate_limiter
    assert limiter is not None
    now = int(datetime.now(UTC).timestamp()) // 3600 * 3600
    for action in ("account_recovery", "account_recovery_request"):
        key = f"ratelimit:{action}:127.0.0.1"
        await limiter.reset(key)
        await limiter.reset(f"{key}:{now}")


async def take_code(browser: Browser) -> str:
    answer = await browser.post(CODE, {"password": PASSWORD})
    assert answer.status_code == 201, answer.text

    return str(answer.json()["recovery_code"])


async def use(browser: Browser, username: str, code: str, password: str = NEW, operation: Any = None) -> Response:
    body = {"username": username, "recovery_code": code, "new_password": password}

    return await browser.post(f"{RECOVERY}/code", body, operation)


# --- the student's own code -------------------------------------------------------------------------------------------


async def test_the_code_sets_a_new_password_and_works_once(client: AsyncClient, db_session: AsyncSession):
    student = (await register(client)).json()["id"]
    tablet = await signed_in(client)
    code = await take_code(tablet)
    stranger = Browser(client)

    done = await use(stranger, "ahmad_11", code)

    assert (done.status_code, done.json()["username"]) == (200, "ahmad_11")
    assert done.json()["recovery_code"] != code
    assert "session_id" not in stranger.cookies
    assert (await tablet.get(ME)).status_code == 401
    assert (await stranger.sign_in(password=PASSWORD)).status_code == 401
    assert (await stranger.sign_in(password=NEW)).status_code == 200
    assert (await stranger.get(ME)).json()["id"] == student
    assert said(await use(stranger, "ahmad_11", code, "another password")) == (403, "recovery_refused")
    assert (await use(stranger, "ahmad_11", done.json()["recovery_code"], "another password")).status_code == 200
    assert [kind for kind, _, _ in await events(db_session, LEDGER, "AccountRecovered")] == ["AccountRecovered"] * 2


async def test_a_siblings_name_with_ones_own_code_changes_nothing(client: AsyncClient):
    """The example of D158."""
    for username in ("ahmad_11", "omar_12"):
        await register(client, username, family_phone="+962790000000")
    ahmad, omar = await signed_in(client), await signed_in(client, "omar_12")
    code = await take_code(ahmad)
    await take_code(omar)

    assert said(await use(ahmad, "omar_12", code)) == (403, "recovery_refused")
    assert (await omar.get(ME)).status_code == 200
    assert (await Browser(client).sign_in("omar_12")).status_code == 200


async def test_the_refusal_does_not_say_which_accounts_exist(client: AsyncClient):
    await register(client)
    await register(client, "omar_12")
    code = await take_code(await signed_in(client))
    stranger = Browser(client)

    answers = [await use(stranger, *asked) for asked in (("nobody_1", code), ("omar_12", code), ("ahmad_11", "0000"))]

    assert {said(answer) for answer in answers} == {(403, "recovery_refused")}
    assert len({answer.json()["detail"] for answer in answers}) == 1


async def test_the_code_is_read_however_it_is_typed(client: AsyncClient):
    await register(client)
    code = await take_code(await signed_in(client))
    arabic = code.lower().replace("-", " ").translate(str.maketrans("0123456789", "٠١٢٣٤٥٦٧٨٩"))

    assert (await use(Browser(client), " AHMAD_11 ", arabic)).status_code == 200


async def test_a_new_code_voids_the_old_and_needs_the_password(client: AsyncClient, db_session: AsyncSession):
    """D159: the paper that was lost is worth nothing, and an open tablet is not enough."""
    await register(client)
    tablet = await signed_in(client)
    assert (await tablet.get(CODE)).json() == {"issued_at": None}
    old = await take_code(tablet)

    assert said(await tablet.post(CODE, {"password": "a guess"})) == (403, "password_incorrect")
    new = await take_code(tablet)

    assert new != old
    status = (await tablet.get(CODE)).json()
    assert (list(status), status["issued_at"] is None) == (["issued_at"], False)
    assert said(await use(tablet, "ahmad_11", old)) == (403, "recovery_refused")
    assert (await tablet.get(ME)).status_code == 200
    assert (await use(tablet, "ahmad_11", new)).status_code == 200


async def test_a_lost_answer_can_be_asked_for_again(client: AsyncClient):
    await register(client)
    tablet, operation, second = await signed_in(client), uuid4(), uuid4()

    first = await tablet.post(CODE, {"password": PASSWORD}, operation)
    again = await tablet.post(CODE, {"password": PASSWORD}, operation)
    code = first.json()["recovery_code"]
    done = await use(tablet, "ahmad_11", code, operation=second)
    done_again = await use(tablet, "ahmad_11", code, operation=second)

    assert again.json() == first.json()
    assert (done_again.json(), done_again.headers["Idempotency-Replayed"]) == (done.json(), "true")


async def test_no_code_and_no_password_is_stored(client: AsyncClient, db_session: AsyncSession):
    await register(client)
    code = await take_code(await signed_in(client))
    done = await use(Browser(client), "ahmad_11", code)
    stored = ""
    for table in ("operation", "outbox_event", "recovery_code", "recovery_request"):
        stored += str((await db_session.execute(text(f"SELECT t::text FROM s01_identity.{table} t"))).all())

    for secret in (code, done.json()["recovery_code"]):
        assert secret not in stored
        assert secret.replace("-", "") not in stored
    assert NEW not in stored


async def test_a_code_used_twice_at_once_works_once(a_session_per_request: AsyncClient, db_session: AsyncSession):
    client = a_session_per_request
    await register(client)
    code = await take_code(await signed_in(client))

    answers = await asyncio.gather(*(use(Browser(client), "ahmad_11", code, f"password {n}") for n in range(4)))

    assert sorted(answer.status_code for answer in answers) == [200, 403, 403, 403]


@pytest.mark.parametrize("password", ["short", "ahmad_11"])
async def test_the_new_password_keeps_the_rules(client: AsyncClient, password: str):
    await register(client)
    code = await take_code(await signed_in(client))

    assert (await use(Browser(client), "ahmad_11", code, password)).status_code == 422
    assert (await use(Browser(client), "ahmad_11", code)).status_code == 200


async def test_a_closed_account_is_not_opened(client: AsyncClient):
    await register(client)
    tablet = await signed_in(client)
    code = await take_code(tablet)
    assert (await tablet.send("DELETE", "/api/v1/users/ahmad_11", json={"password": PASSWORD})).status_code == 200

    assert said(await use(tablet, "ahmad_11", code)) == (403, "recovery_refused")


async def test_a_reset_by_email_voids_the_code(client: AsyncClient, db_session: AsyncSession, delivered: list[dict[str, Any]]):
    """D159, by the link itself. The address is confirmed here by hand, as a student's is at sign-up."""
    email = "ahmad_11@example.com"
    await register(client)
    code = await take_code(await signed_in(client))
    await db_session.execute(update(User).values(email=email, email_verified=True))
    await db_session.commit()
    await reset_recovery_budgets(email)
    await client.post("/api/v1/auth/password/reset-request", json={"email": email})
    token = delivered[0]["link"].split("token=")[1]

    reset = await client.post("/api/v1/auth/password/reset-confirm", json={"token": token, "new_password": NEW})

    assert reset.status_code == 200, reset.text
    assert said(await use(Browser(client), "ahmad_11", code)) == (403, "recovery_refused")
    assert len(await events(db_session, LEDGER, "RecoveryCodeVoided")) == 1


async def test_guessing_codes_is_slowed(client: AsyncClient):
    answers = [await use(Browser(client), "ahmad_11", f"{n:016d}") for n in range(31)]

    assert [answer.status_code for answer in answers] == [403] * 30 + [429]


# --- a request that a person decides ----------------------------------------------------------------------------------


async def ask(client: AsyncClient, username: str | None = "ahmad_11") -> tuple[str, str]:
    """Answers the request's token and its reference."""
    asked = await Browser(client).post(REQUESTS, {"username": username, "statement": "نسيت كلمة المرور وضاع الرمز"})
    assert asked.status_code == 201, asked.text
    page, token = asked.json()["link"].split("#")
    assert page.endswith("/recover/request")

    return token, asked.json()["reference"]


async def staff(client: AsyncClient, db: AsyncSession, make_account: Any, *permissions: str) -> Browser:
    name = f"staff_{uuid4().hex[:8]}"
    account = await make_account(name="Staff", username=name, email=f"{name}@example.com", password=PASSWORD)
    role = Role(name=name)
    db.add(role)
    await db.flush()
    db.add_all([RolePermission(role_id=role.id, permission_name=one) for one in permissions])
    db.add(UserRole(user_id=account["id"], role_id=role.id))
    await db.commit()
    browser = Browser(client)
    await browser.sign_in_as_staff(name, PASSWORD)

    return browser


@pytest.fixture
async def support(client: AsyncClient, db_session: AsyncSession, make_account: Any) -> Browser:
    return await staff(client, db_session, make_account, "recovery.read", "recovery.decide")


@pytest.fixture
async def owner(client: AsyncClient, test_superuser: dict[str, Any]) -> Browser:
    browser = Browser(client)
    await browser.sign_in_as_staff(test_superuser["username"], test_superuser["password"])

    return browser


def approval(**changes: Any) -> dict[str, Any]:
    return {
        "decision": "approve",
        "username": "ahmad_11",
        "basis": "free_account",
        "evidence": ["linked_proof"],
        "reason": "طابقنا الوسيلة المربوطة سابقًا",
        **changes,
    }


async def decide(browser: Browser, body: dict[str, Any]) -> Response:
    """On the request that has waited longest."""
    waiting = (await browser.get(REQUESTS)).json()["requests"] or (await browser.get(REQUESTS, state="referred")).json()[
        "requests"
    ]

    return await browser.post(f"{REQUESTS}/{waiting[0]['id']}/decide", body)


async def complete(client: AsyncClient, token: str, password: str = NEW) -> Response:
    return await Browser(client).post(f"{REQUESTS}/complete", {"token": token, "new_password": password})


async def test_an_approved_request_sets_the_password_once(client: AsyncClient, owner: Browser, db_session: AsyncSession):
    await register(client)
    tablet = await signed_in(client)
    old = await take_code(tablet)
    token, reference = await ask(client, None)

    assert said(await complete(client, token)) == (409, "recovery_not_approved")
    # Asking stops nobody's study.
    assert (await tablet.get(ME)).status_code == 200
    approved = await decide(owner, approval())
    assert (approved.status_code, approved.json()["state"], approved.json()["reference"]) == (200, "approved", reference)
    assert (await tablet.get(ME)).status_code == 200
    followed = (await Browser(client).post(f"{REQUESTS}/open", {"token": token})).json()
    assert (followed["state"], followed["usable"]) == ("approved", True)
    assert "ahmad" not in str(followed)

    done = await complete(client, token)

    assert (done.status_code, done.json()["username"]) == (200, "ahmad_11")
    assert (await tablet.get(ME)).status_code == 401
    assert (await tablet.sign_in(password=NEW)).status_code == 200
    assert said(await complete(client, token)) == (409, "recovery_not_approved")
    assert said(await use(Browser(client), "ahmad_11", old)) == (403, "recovery_refused")
    decision = (await db_session.scalars(select(RecoveryDecision))).one()
    assert (decision.decision, decision.evidence, decision.basis) == ("approve", ["linked_proof"], "free_account")
    kinds = [
        kind for kind, _, _ in await events(db_session, LEDGER, "RecoveryRequested", "RecoveryDecided", "AccountRecovered")
    ]
    assert kinds == ["RecoveryRequested", "RecoveryDecided", "AccountRecovered"]


@pytest.mark.parametrize(
    ("basis", "evidence", "missing"),
    [
        ("free_account", ["family_phone"], ["linked_proof"]),
        ("personal_subscription", ["family_phone", "payment_reference"], ["linked_proof"]),
        ("personal_subscription", ["linked_proof"], ["payment_reference"]),
        ("school_subscription", ["family_phone", "school_activation"], ["school_confirmation"]),
        ("school_subscription", [], ["school_activation", "school_confirmation"]),
    ],
)
async def test_the_family_phone_or_a_receipt_alone_is_never_enough(
    client: AsyncClient, owner: Browser, basis: str, evidence: list[str], missing: list[str]
):
    await register(client, family_phone="+962790000000")
    token, _ = await ask(client)

    refused = await decide(owner, approval(basis=basis, evidence=evidence))

    assert said(refused) == (422, "evidence_missing")
    assert refused.json()["missing"] == missing
    assert said(await complete(client, token)) == (409, "recovery_not_approved")


async def test_no_route_takes_a_phone_code(client: AsyncClient):
    """D157: a code to the family's number is no way in, so there is nothing to send one to."""
    paths = (await client.get("/openapi.json")).json()["paths"] if (await client.get("/openapi.json")).is_success else {}

    assert not [path for path in paths if "phone" in path or "sms" in path]


async def test_conflicting_information_goes_to_an_owner(client: AsyncClient, support: Browser, test_superuser: dict):
    await register(client)
    token, _ = await ask(client)

    assert (await decide(support, {"decision": "refer", "reason": "معلومات متعارضة"})).json()["state"] == "referred"
    assert said(await decide(support, approval())) == (403, "owner_only")
    assert said(await complete(client, token)) == (409, "recovery_not_approved")

    owner = Browser(client)
    await owner.sign_in_as_staff(test_superuser["username"], test_superuser["password"])
    settled = await decide(owner, approval())
    assert (settled.status_code, [one["decision"] for one in settled.json()["decisions"]]) == (200, ["refer", "approve"])
    assert (await complete(client, token)).status_code == 200


async def test_only_an_owner_approves_whatever_a_role_holds(
    client: AsyncClient, db_session: AsyncSession, make_account: Any, owner: Browser
):
    """Nobody referred this request, and the role holds every permission there is (D282)."""
    await register(client)
    token, _ = await ask(client)
    everything = await staff(client, db_session, make_account, *all_permissions())

    assert said(await decide(everything, approval())) == (403, "owner_only")
    assert said(await complete(client, token)) == (409, "recovery_not_approved")
    assert (await decide(owner, approval())).json()["state"] == "approved"


async def test_a_refused_request_changes_nothing_and_is_not_decided_again(client: AsyncClient, support: Browser):
    await register(client)
    token, _ = await ask(client)
    refused = await decide(support, {"decision": "refuse", "reason": "لم تثبت الملكية"})

    again = await support.post(f"{REQUESTS}/{refused.json()['id']}/decide", approval())

    assert said(again) == (409, "recovery_decided")
    assert said(await complete(client, token)) == (409, "recovery_not_approved")
    assert (await Browser(client).sign_in()).status_code == 200


async def test_two_requests_cannot_both_hold_one_account(client: AsyncClient, owner: Browser):
    await register(client)
    await ask(client)
    await ask(client)
    assert (await decide(owner, approval())).status_code == 200

    assert said(await decide(owner, approval())) == (409, "recovery_conflict")


async def test_an_approval_does_not_wait_for_ever(client: AsyncClient, owner: Browser, db_session: AsyncSession):
    await register(client)
    token, _ = await ask(client)
    await decide(owner, approval())
    await db_session.execute(update(RecoveryRequest).values(approved_until=datetime.now(UTC) - timedelta(seconds=1)))
    await db_session.commit()

    assert said(await complete(client, token)) == (409, "recovery_not_approved")
    assert (await Browser(client).post(f"{REQUESTS}/open", {"token": token})).json()["usable"] is False


async def test_only_those_allowed_see_and_decide(
    client: AsyncClient, db_session: AsyncSession, make_account: Any, support: Browser
):
    await register(client)
    await ask(client)
    request_id = (await support.get(REQUESTS)).json()["requests"][0]["id"]
    student = await signed_in(client)
    reader = await staff(client, db_session, make_account, "recovery.read")

    assert (await Browser(client).get(REQUESTS)).status_code == 401
    assert (await student.get(REQUESTS)).status_code == 403
    assert (await reader.get(REQUESTS)).status_code == 200
    for browser in (student, reader):
        assert (await browser.post(f"{REQUESTS}/{request_id}/decide", approval())).status_code == 403


async def test_a_staff_account_is_not_recovered_here(client: AsyncClient, owner: Browser, test_superuser: dict):
    await ask(client, test_superuser["username"])

    refused = await decide(owner, approval(username=test_superuser["username"]))

    assert said(refused) == (404, "recovery_request_not_found")


async def test_asking_says_nothing_about_an_account(client: AsyncClient, db_session: AsyncSession):
    await register(client)
    answers = [
        await Browser(client).post(REQUESTS, {"username": name, "statement": "x"}) for name in ("ahmad_11", "nobody_1", None)
    ]

    assert [(answer.status_code, set(answer.json())) for answer in answers] == [(201, {"reference", "link"})] * 3
    assert await db_session.scalar(select(func.count()).select_from(RecoveryCode)) == 0


async def test_a_token_that_was_not_signed_here_opens_nothing(client: AsyncClient):
    for token in ("x", "A" * 64):
        assert said(await Browser(client).post(f"{REQUESTS}/open", {"token": token})) == (404, "recovery_request_not_found")
        assert said(await complete(client, token)) == (404, "recovery_request_not_found")
