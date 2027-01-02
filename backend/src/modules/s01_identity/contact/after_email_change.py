"""What the base's confirmed email change means for a student. Apart from the service, because ``auth`` is built with it."""

from datetime import UTC, datetime
from typing import Any

from crudauth import HookContext
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from ...common.events import record_event
from ..ledger import LEDGER
from ..student.models import Student
from .constants import CONTACT_CONFIRMED


async def record_the_confirmed_email(user: dict[str, Any], *, db: AsyncSession, context: HookContext) -> None:
    """The link was opened from the new mailbox: it is confirmed, and the one given at sign-up is of no use any more."""
    changed = await db.execute(
        update(Student)
        .where(Student.account_id == user["id"])
        .values(unverified_email=None, email_verified_at=datetime.now(UTC), version=Student.version + 1)
        .returning(Student.id, Student.version)
        .execution_options(synchronize_session=False)
    )
    row = changed.one_or_none()
    if row is not None:
        await record_event(db, LEDGER, CONTACT_CONFIRMED, record_id=row.id, record_version=row.version)
    await db.commit()
