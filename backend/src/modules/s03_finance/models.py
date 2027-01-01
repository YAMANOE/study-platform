import uuid
from datetime import UTC, datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, SmallInteger, String, Uuid, text
from sqlalchemy.orm import Mapped, mapped_column

from ...infrastructure.database.session import Base
from . import SCHEMA
from .constants import (
    BATCH_MAX_CODES,
    LABEL_MAX_LENGTH,
    MAX_MONTHS,
    REASON_MAX_LENGTH,
    TAIL_LENGTH,
    TRANSFER_REF_MAX_LENGTH,
)

# ``student_id``, ``issued_by`` and ``revoked_by`` are S01's, ``entitlement_id`` is S04's: no foreign keys (D250).


class CodeBatch(Base):
    """Up to 200 codes made at once under one label, for paper. They open nothing before ``activated_at``."""

    __tablename__ = "code_batch"
    __table_args__ = (
        CheckConstraint("plan IN ('basic', 'plus', 'pro')", name="plan"),
        CheckConstraint(f"months BETWEEN 1 AND {MAX_MONTHS}", name="months"),
        CheckConstraint(f"size BETWEEN 1 AND {BATCH_MAX_CODES}", name="size"),
        CheckConstraint("(activated_at IS NULL) = (activated_by IS NULL)", name="activation"),
        CheckConstraint(
            "(stopped_at IS NULL) = (stopped_by IS NULL) AND (stopped_at IS NULL) = (stop_reason IS NULL)", name="stop"
        ),
        Index("ix_code_batch_issued_at_id", "issued_at", "id"),
        {"schema": SCHEMA},
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True)
    label: Mapped[str] = mapped_column(String(LABEL_MAX_LENGTH))
    reason: Mapped[str] = mapped_column(String(REASON_MAX_LENGTH))
    plan: Mapped[str] = mapped_column(String(10))
    months: Mapped[int] = mapped_column(SmallInteger)
    size: Mapped[int] = mapped_column(SmallInteger)
    issued_by: Mapped[int]
    issued_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    activated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
    activated_by: Mapped[int | None] = mapped_column(default=None)
    stopped_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
    stopped_by: Mapped[int | None] = mapped_column(default=None)
    stop_reason: Mapped[str | None] = mapped_column(String(REASON_MAX_LENGTH), default=None)
    version: Mapped[int] = mapped_column(default=1)


class ActivationCode(Base):
    """A code good once. The code itself is not kept.

    Either an owner issued it for one bank transfer and one account (D247), or it is one of a batch: then it names a
    student only once used, and ``serial`` is its place on the sheet.
    """

    __tablename__ = "activation_code"
    __table_args__ = (
        CheckConstraint("plan IN ('basic', 'plus', 'pro')", name="plan"),
        CheckConstraint(f"months BETWEEN 1 AND {MAX_MONTHS}", name="months"),
        CheckConstraint("used_at IS NULL OR revoked_at IS NULL", name="one_end"),
        CheckConstraint("(used_at IS NULL) = (entitlement_id IS NULL)", name="use"),
        CheckConstraint(
            "(revoked_at IS NULL) = (revoked_by IS NULL) AND (revoked_at IS NULL) = (revoke_reason IS NULL)", name="revocation"
        ),
        CheckConstraint(
            "CASE WHEN batch_id IS NULL THEN student_id IS NOT NULL AND transfer_ref IS NOT NULL AND serial IS NULL"
            " ELSE transfer_ref IS NULL AND serial IS NOT NULL AND (student_id IS NULL) = (used_at IS NULL) END",
            name="kind",
        ),
        # Once a code is revoked, the same transfer may have another.
        Index("uq_activation_code_transfer", "transfer_ref", unique=True, postgresql_where=text("revoked_at IS NULL")),
        Index("ix_activation_code_issued_at_id", "issued_at", "id"),
        Index("ix_activation_code_student_id", "student_id"),
        Index("uq_activation_code_batch_serial", "batch_id", "serial", unique=True),
        {"schema": SCHEMA},
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True)
    code_digest: Mapped[str] = mapped_column(String(64), unique=True)
    tail: Mapped[str] = mapped_column(String(TAIL_LENGTH))
    student_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    plan: Mapped[str] = mapped_column(String(10))
    months: Mapped[int] = mapped_column(SmallInteger)
    transfer_ref: Mapped[str | None] = mapped_column(String(TRANSFER_REF_MAX_LENGTH))
    issued_by: Mapped[int]
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    issued_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default_factory=lambda: datetime.now(UTC))
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
    entitlement_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, default=None)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
    revoked_by: Mapped[int | None] = mapped_column(default=None)
    revoke_reason: Mapped[str | None] = mapped_column(String(REASON_MAX_LENGTH), default=None)
    version: Mapped[int] = mapped_column(default=1)
    batch_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey(f"{SCHEMA}.code_batch.id"), default=None)
    serial: Mapped[int | None] = mapped_column(SmallInteger, default=None)
