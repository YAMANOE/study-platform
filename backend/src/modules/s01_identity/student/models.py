import uuid
from datetime import UTC, datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, SmallInteger, String, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from ....infrastructure.database.models import TimestampMixin
from ....infrastructure.database.session import Base
from .. import SCHEMA
from ..user.constants import EMAIL_MAX_LENGTH
from .constants import (
    DEVICE_NAME_MAX_LENGTH,
    FAMILY_PHONE_MAX_LENGTH,
    TRACK_MAX_LENGTH,
    WATERMARK_CODE_LENGTH,
    AccountKind,
)


class Student(Base, TimestampMixin):
    """A student. ``id`` never changes, whatever happens to the username, phone, email or grade (D157).

    The username, password and display name live on the login row, ``account_id``. ``family_phone`` is a way to
    reach the family: siblings share one, so it is not unique, and nobody is found or signed in by it. It is looked up
    only to count how many accounts confirmed the same one.

    A confirmed email is on the login row, where it is unique and can recover the account. One that was never confirmed
    is ``unverified_email`` here, where it opens nothing and takes the address from nobody.
    """

    __tablename__ = "student"
    __table_args__ = (
        CheckConstraint("grade IN (11, 12)", name="grade"),
        Index("ix_student_created_at_id", "created_at", "id"),
        CheckConstraint("track IS NULL OR grade = 12", name="track"),
        CheckConstraint("account_kind IN ('real', 'demo', 'test')", name="account_kind"),
        {"schema": SCHEMA},
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default_factory=uuid.uuid4, init=False)
    account_id: Mapped[int] = mapped_column(ForeignKey(f"{SCHEMA}.user.id"), unique=True)
    grade: Mapped[int] = mapped_column(SmallInteger)
    # Drawn over the pages the student reads (D123). Random, so it leads back to the account only through this row.
    watermark_code: Mapped[str] = mapped_column(String(WATERMARK_CODE_LENGTH), unique=True)
    # A field of ``study_field/study_plan.toml``. Null in grade 11, and in grade 12 on an account from before it was asked.
    track: Mapped[str | None] = mapped_column(String(TRACK_MAX_LENGTH), default=None)
    family_phone: Mapped[str | None] = mapped_column(String(FAMILY_PHONE_MAX_LENGTH), index=True, default=None)
    family_phone_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
    unverified_email: Mapped[str | None] = mapped_column(String(EMAIL_MAX_LENGTH), default=None)
    email_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
    # What the student said at sign-up. It opens nothing: consent asks for a birth date (D246).
    says_adult: Mapped[bool | None] = mapped_column(default=None)
    # Set by ``service.mark_account`` alone. No request names it, and no answer to a student shows it.
    account_kind: Mapped[str] = mapped_column(String(10), default=AccountKind.REAL, server_default=AccountKind.REAL)
    version: Mapped[int] = mapped_column(default=1)


class StudentDevice(Base, TimestampMixin):
    """A device a student registered: one browser, recognised by ``browser_key``.

    See ``infrastructure.auth.browser`` for where the key comes from.
    """

    __tablename__ = "student_device"
    __table_args__ = (UniqueConstraint("student_id", "browser_key"), {"schema": SCHEMA})

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default_factory=uuid.uuid4, init=False)
    student_id: Mapped[uuid.UUID] = mapped_column(ForeignKey(f"{SCHEMA}.student.id"))
    name: Mapped[str] = mapped_column(String(DEVICE_NAME_MAX_LENGTH))
    browser_key: Mapped[str] = mapped_column(String(64))
    last_activity_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default_factory=lambda: datetime.now(UTC), init=False
    )
    version: Mapped[int] = mapped_column(default=1)
