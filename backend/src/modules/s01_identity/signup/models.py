import uuid
from datetime import UTC, datetime

from sqlalchemy import DateTime, Index, String, Uuid, text
from sqlalchemy.orm import Mapped, mapped_column

from ....infrastructure.database.session import Base
from .. import SCHEMA
from ..contact.constants import PHONE_LENGTH
from ..user.constants import EMAIL_MAX_LENGTH, USERNAME_MAX_LENGTH


class Signup(Base):
    """A sign-up under way. It is no account: nobody can sign in with it. The row goes when the account is made, or
    when its hour is over.

    Its token is signed from ``id`` and is not stored. The username is held once a code was confirmed, and not before:
    otherwise anyone could hold names, and a student who lost the page could not start again with theirs.
    """

    __tablename__ = "signup"
    __table_args__ = (
        Index(
            "uq_signup_username_held",
            "username",
            unique=True,
            postgresql_where=text("family_phone_verified_at IS NOT NULL OR email_verified_at IS NOT NULL"),
        ),
        {"schema": SCHEMA},
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True)
    username: Mapped[str] = mapped_column(String(USERNAME_MAX_LENGTH))
    hashed_password: Mapped[str] = mapped_column(String(100))
    family_phone: Mapped[str] = mapped_column(String(PHONE_LENGTH))
    email: Mapped[str] = mapped_column(String(EMAIL_MAX_LENGTH))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default_factory=lambda: datetime.now(UTC), init=False)
    family_phone_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
    email_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
    version: Mapped[int] = mapped_column(default=1)
