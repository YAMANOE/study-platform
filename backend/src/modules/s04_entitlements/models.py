import uuid
from datetime import UTC, datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, String, UniqueConstraint, Uuid, text
from sqlalchemy.orm import Mapped, mapped_column

from ...infrastructure.database.session import Base
from . import SCHEMA
from .constants import FEATURE_KEY_MAX_LENGTH, REASON_MAX_LENGTH, UsageState

# ``student_id``, ``granted_by`` and ``revoked_by`` are S01's, and no foreign keys: a module's tables stand alone (D250).


class Entitlement(Base):
    """One plan for one student over one period.

    Never deleted and never extended: another period is another row, so the rows are the history. Quotas belong to the
    row, which is why they start again with the next period and carry nothing over (D196).
    """

    __tablename__ = "entitlement"
    __table_args__ = (
        CheckConstraint("plan IN ('basic', 'plus', 'pro')", name="plan"),
        CheckConstraint("ends_at > starts_at", name="period"),
        CheckConstraint(
            "(revoked_at IS NULL) = (revoked_by IS NULL) AND (revoked_at IS NULL) = (revoke_reason IS NULL)", name="revocation"
        ),
        Index("ix_entitlement_student_id_starts_at", "student_id", "starts_at"),
        # Who has a plan now: the periods not over yet, out of every one there ever was.
        Index("ix_entitlement_plan_ends_at", "plan", "ends_at", postgresql_where=text("revoked_at IS NULL")),
        {"schema": SCHEMA},
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default_factory=uuid.uuid4, init=False)
    student_id: Mapped[uuid.UUID] = mapped_column(Uuid)
    plan: Mapped[str] = mapped_column(String(10))
    source: Mapped[str] = mapped_column(String(20))
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    ends_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    reason: Mapped[str] = mapped_column(String(REASON_MAX_LENGTH))
    granted_by: Mapped[int]
    """The login row of the member of staff."""
    granted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default_factory=lambda: datetime.now(UTC), init=False)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
    revoked_by: Mapped[int | None] = mapped_column(default=None)
    revoke_reason: Mapped[str | None] = mapped_column(String(REASON_MAX_LENGTH), default=None)
    version: Mapped[int] = mapped_column(default=1)


class UsageReservation(Base):
    """Units of one counted feature, held for an action and then confirmed or released.

    ``operation_id`` is the action's own, so sending the action again holds nothing more (D207, case 3).
    """

    __tablename__ = "usage_reservation"
    __table_args__ = (
        UniqueConstraint("student_id", "feature_key", "operation_id"),
        CheckConstraint("amount > 0", name="amount"),
        CheckConstraint("state IN ('reserved', 'confirmed', 'released')", name="state"),
        Index("ix_usage_reservation_entitlement_id_feature_key", "entitlement_id", "feature_key"),
        {"schema": SCHEMA},
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default_factory=uuid.uuid4, init=False)
    student_id: Mapped[uuid.UUID] = mapped_column(Uuid)
    entitlement_id: Mapped[uuid.UUID] = mapped_column(ForeignKey(f"{SCHEMA}.entitlement.id"))
    feature_key: Mapped[str] = mapped_column(String(FEATURE_KEY_MAX_LENGTH))
    operation_id: Mapped[uuid.UUID] = mapped_column(Uuid)
    amount: Mapped[int]
    state: Mapped[str] = mapped_column(String(10), default=UsageState.RESERVED.value)
    reserved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default_factory=lambda: datetime.now(UTC))
    settled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
    version: Mapped[int] = mapped_column(default=1)
