"""Writing what was done through the administration. Every module calls this; only this module writes the table (D250)."""

import uuid
from dataclasses import dataclass

from sqlalchemy.ext.asyncio import AsyncSession

from ...infrastructure.auth.admin_door import acting_device
from ...infrastructure.logging.config import generate_correlation_id, get_correlation_id
from .constants import ActorKind, Outcome, TargetKind
from .models import AdminAction

__all__ = ["Actor", "TargetKind", "record_action", "record_refusal", "staff"]


@dataclass(frozen=True)
class Actor:
    kind: ActorKind
    id: str


def staff(account_id: int) -> Actor:
    return Actor(ActorKind.STAFF, str(account_id))


async def record_action(
    db: AsyncSession,
    actor: Actor,
    action: str,
    *,
    on: tuple[TargetKind, uuid.UUID | int | str] | None = None,
    detail: str | None = None,
    reason: str | None = None,
    outcome: Outcome = Outcome.DONE,
) -> None:
    """Write it in the caller's open transaction: it is there only if the change is, and the change only if it is."""
    device = acting_device.get()
    db.add(
        AdminAction(
            actor_kind=actor.kind.value,
            actor_id=actor.id,
            action=action,
            outcome=outcome.value,
            target_kind=on[0].value if on else None,
            target_id=str(on[1]) if on else None,
            detail=detail,
            reason=reason,
            device=device.name if device else None,
            browser_key=device.browser_key if device else None,
            trace_id=get_correlation_id() or generate_correlation_id(),
        )
    )
    await db.flush()


async def record_refusal(db: AsyncSession, account_id: int, permission: str) -> None:
    """Keep that a member of staff was turned away. The request ends here, so this commits."""
    await record_action(db, staff(account_id), permission, outcome=Outcome.REFUSED)
    await db.commit()
