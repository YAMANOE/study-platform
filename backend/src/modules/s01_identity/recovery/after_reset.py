"""What a password reset by email means for the recovery code. Apart from the service, because ``auth`` is built with it."""

from typing import Any

from crudauth import HookContext
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from ...common.events import record_event
from ..ledger import LEDGER
from ..student.models import Student
from .constants import CODE_VOIDED
from .models import RecoveryCode


async def void_the_recovery_code(user: dict[str, Any], *, db: AsyncSession, context: HookContext) -> None:
    """The way in by email was used because the code was lost, so the lost one stops working (D159).

    The next one is not issued here: this answer goes to a link, and the student takes it once signed in.
    """
    voided = await db.execute(
        delete(RecoveryCode)
        .where(RecoveryCode.student_id.in_(select(Student.id).where(Student.account_id == user["id"])))
        .returning(RecoveryCode.student_id, RecoveryCode.version)
    )
    row = voided.one_or_none()
    if row is not None:
        await record_event(db, LEDGER, CODE_VOIDED, record_id=row.student_id, record_version=row.version + 1)
    await db.commit()
