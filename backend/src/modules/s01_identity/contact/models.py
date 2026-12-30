import uuid
from datetime import UTC, datetime

from sqlalchemy import CheckConstraint, DateTime, Index, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from ....infrastructure.database.session import Base
from .. import SCHEMA
from ..user.constants import EMAIL_MAX_LENGTH
from .constants import CODE_LENGTH


class VerificationCode(Base):
    """One code that was sent. Neither the code nor the address is here: only keyed digests of both.

    ``subject_id`` is the sign-up or the student it was sent for. It is no foreign key: a sign-up's row goes away when
    it ends, and this one still counts against the limit of the number it was sent to.
    """

    __tablename__ = "verification_code"
    __table_args__ = (
        CheckConstraint("channel IN ('whatsapp', 'email')", name="channel"),
        Index("ix_verification_code_subject_id_sent_at", "subject_id", "sent_at"),
        Index("ix_verification_code_destination_digest_sent_at", "destination_digest", "sent_at"),
        {"schema": SCHEMA},
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True)
    subject_id: Mapped[uuid.UUID] = mapped_column(Uuid)
    channel: Mapped[str] = mapped_column(String(10))
    destination_digest: Mapped[str] = mapped_column(String(64))
    code_digest: Mapped[str] = mapped_column(String(64))
    sent_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    attempts: Mapped[int] = mapped_column(default=0)
    consumed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)


class DevelopmentMessage(Base):
    """What the development sender would have sent, code and address in the clear. Empty anywhere real students are:
    the sender that writes it refuses to work there."""

    __tablename__ = "development_message"
    __table_args__ = ({"schema": SCHEMA},)

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True, init=False)
    channel: Mapped[str] = mapped_column(String(10))
    destination: Mapped[str] = mapped_column(String(EMAIL_MAX_LENGTH), index=True)
    code: Mapped[str] = mapped_column(String(CODE_LENGTH))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default_factory=lambda: datetime.now(UTC), init=False)
