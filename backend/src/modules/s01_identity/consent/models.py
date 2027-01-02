import uuid
from datetime import UTC, date, datetime

from sqlalchemy import CheckConstraint, Date, DateTime, ForeignKey, Index, String, Text, Uuid, text
from sqlalchemy.orm import Mapped, mapped_column

from ....infrastructure.database.session import Base
from .. import SCHEMA


class ConsentLink(Base):
    """A link the student sends to a guardian. The token is signed from ``id`` and is not stored."""

    __tablename__ = "consent_link"
    __table_args__ = ({"schema": SCHEMA},)

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True)
    student_id: Mapped[uuid.UUID] = mapped_column(ForeignKey(f"{SCHEMA}.student.id"), index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default_factory=lambda: datetime.now(UTC), init=False)
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)


class Consent(Base):
    """One consent, with its time and the exact text agreed to (D246). Withdrawing it marks the row; nothing is deleted."""

    __tablename__ = "consent"
    __table_args__ = (
        CheckConstraint(
            "(kind = 'guardian' AND link_id IS NOT NULL AND birth_date IS NULL) "
            "OR (kind = 'self' AND link_id IS NULL AND birth_date IS NOT NULL)",
            name="kind",
        ),
        CheckConstraint("(withdrawn_at IS NULL) = (withdrawn_by IS NULL)", name="withdrawal"),
        Index("uq_consent_in_force", "student_id", unique=True, postgresql_where=text("withdrawn_at IS NULL")),
        {"schema": SCHEMA},
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default_factory=uuid.uuid4, init=False)
    student_id: Mapped[uuid.UUID] = mapped_column(ForeignKey(f"{SCHEMA}.student.id"))
    kind: Mapped[str] = mapped_column(String(10))
    text_version: Mapped[str] = mapped_column(String(40))
    text: Mapped[str] = mapped_column(Text)
    given_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    link_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey(f"{SCHEMA}.consent_link.id"), unique=True, default=None)
    birth_date: Mapped[date | None] = mapped_column(Date, default=None)
    """Only for a student who consents alone: what shows they were 18. A minor is never asked for it."""
    withdrawn_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
    withdrawn_by: Mapped[str | None] = mapped_column(String(10), default=None)
    version: Mapped[int] = mapped_column(default=1)
