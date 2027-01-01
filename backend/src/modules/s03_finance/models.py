import uuid
from datetime import UTC, datetime

from sqlalchemy import CheckConstraint, DateTime, Index, SmallInteger, String, Uuid, text
from sqlalchemy.orm import Mapped, mapped_column

from ...infrastructure.database.session import Base
from . import SCHEMA
from .constants import MAX_MONTHS, REASON_MAX_LENGTH, TAIL_LENGTH, TRANSFER_REF_MAX_LENGTH

# ``student_id``, ``issued_by`` and ``revoked_by`` are S01's, ``entitlement_id`` is S04's: no foreign keys (D250).


class ActivationCode(Base):
    """A code an owner issues for one bank transfer, good once and for one account (D247). The code itself is not kept."""

    __tablename__ = "activation_code"
    __table_args__ = (
        CheckConstraint("plan IN ('basic', 'plus', 'pro')", name="plan"),
        CheckConstraint(f"months BETWEEN 1 AND {MAX_MONTHS}", name="months"),
        CheckConstraint("used_at IS NULL OR revoked_at IS NULL", name="one_end"),
        CheckConstraint("(used_at IS NULL) = (entitlement_id IS NULL)", name="use"),
        CheckConstraint(
            "(revoked_at IS NULL) = (revoked_by IS NULL) AND (revoked_at IS NULL) = (revoke_reason IS NULL)", name="revocation"
        ),
        # Once a code is revoked, the same transfer may have another.
        Index("uq_activation_code_transfer", "transfer_ref", unique=True, postgresql_where=text("revoked_at IS NULL")),
        Index("ix_activation_code_issued_at_id", "issued_at", "id"),
        Index("ix_activation_code_student_id", "student_id"),
        {"schema": SCHEMA},
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True)
    code_digest: Mapped[str] = mapped_column(String(64), unique=True)
    tail: Mapped[str] = mapped_column(String(TAIL_LENGTH))
    student_id: Mapped[uuid.UUID] = mapped_column(Uuid)
    plan: Mapped[str] = mapped_column(String(10))
    months: Mapped[int] = mapped_column(SmallInteger)
    transfer_ref: Mapped[str] = mapped_column(String(TRANSFER_REF_MAX_LENGTH))
    issued_by: Mapped[int]
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    issued_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default_factory=lambda: datetime.now(UTC))
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
    entitlement_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, default=None)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
    revoked_by: Mapped[int | None] = mapped_column(default=None)
    revoke_reason: Mapped[str | None] = mapped_column(String(REASON_MAX_LENGTH), default=None)
    version: Mapped[int] = mapped_column(default=1)
