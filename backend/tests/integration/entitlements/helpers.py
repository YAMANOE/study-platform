"""What the entitlement and consent tests share."""

from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

from httpx import AsyncClient, Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.modules.common.ledger import Ledger
from src.modules.s01_identity.consent.constants import CONSENT_TEXTS, TEXT_VERSION, ConsentKind
from src.modules.s01_identity.consent.models import Consent
from src.modules.s04_entitlements.catalogue import Plan
from src.modules.s04_entitlements.constants import Source
from src.modules.s04_entitlements.models import Entitlement
from tests.integration.skeleton.test_students import register


def said(answer: Response) -> tuple[int, str | None]:
    return answer.status_code, answer.json().get("code")


async def send(
    client: AsyncClient, url: str, body: Any = None, csrf: str | None = None, operation: UUID | None = None
) -> Response:
    headers = {"Idempotency-Key": str(operation or uuid4())}
    if csrf is not None:
        headers["X-CSRF-Token"] = csrf

    return await client.post(url, json=body, headers=headers)


async def hold(db: AsyncSession, student_id: UUID | str, plan: Plan, *, starts: int = -1, ends: int = 30) -> Entitlement:
    """Put a plan in place without the staff route. Days from now."""
    now = datetime.now(UTC)
    entitlement = Entitlement(
        student_id=UUID(str(student_id)),
        plan=plan.value,
        source=Source.ADMINISTRATIVE.value,
        starts_at=now + timedelta(days=starts),
        ends_at=now + timedelta(days=ends),
        reason="test",
        granted_by=0,
    )
    db.add(entitlement)
    await db.commit()

    return entitlement


async def consented(db: AsyncSession, student_id: UUID | str) -> Consent:
    """Put an adult's consent in place."""
    consent = Consent(
        student_id=UUID(str(student_id)),
        kind=ConsentKind.SELF.value,
        text_version=TEXT_VERSION,
        text=CONSENT_TEXTS[ConsentKind.SELF],
        given_at=datetime.now(UTC),
        birth_date=datetime(2000, 1, 1).date(),
    )
    db.add(consent)
    await db.commit()

    return consent


async def subscribed(client: AsyncClient, db: AsyncSession, username: str = "ahmad_11", plan: Plan = Plan.BASIC) -> Response:
    """Register a student with consent and a plan: whoever studies beyond the trial lesson."""
    registered = await register(client, username)
    await consented(db, registered.json()["id"])
    await hold(db, registered.json()["id"], plan)

    return registered


async def events(db: AsyncSession, ledger: Ledger, *types: str) -> list[tuple[str, str, int]]:
    """Type, record and version of each event recorded, of these types when any is named."""
    outbox = ledger.outbox
    found = await db.execute(
        select(outbox.c.event_type, outbox.c.record_id, outbox.c.record_version).order_by(outbox.c.position)
    )

    return [(kind, record, version) for kind, record, version in found.tuples() if not types or kind in types]
