import uuid
from datetime import UTC, datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, SmallInteger, String, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from ....infrastructure.database.models import TimestampMixin
from ....infrastructure.database.session import Base
from .. import SCHEMA
from .constants import DEVICE_NAME_MAX_LENGTH, FAMILY_PHONE_MAX_LENGTH, TRACK_MAX_LENGTH, WATERMARK_CODE_LENGTH


class Student(Base, TimestampMixin):
    """A student. ``id`` never changes, whatever happens to the username, phone, email or grade (D157).

    The username, password and display name live on the login row, ``account_id``. ``family_phone`` is a way to
    reach the family: siblings share one, so it is not unique and nothing looks a student up by it.
    """

    __tablename__ = "student"
    __table_args__ = (CheckConstraint("grade IN (11, 12)", name="grade"), {"schema": SCHEMA})

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default_factory=uuid.uuid4, init=False)
    account_id: Mapped[int] = mapped_column(ForeignKey(f"{SCHEMA}.user.id"), unique=True)
    grade: Mapped[int] = mapped_column(SmallInteger)
    # Drawn over the pages the student reads (D123). Random, so it leads back to the account only through this row.
    watermark_code: Mapped[str] = mapped_column(String(WATERMARK_CODE_LENGTH), unique=True)
    # Free text: the plan documents count the tracks of each study plan (D248) and do not name them.
    track: Mapped[str | None] = mapped_column(String(TRACK_MAX_LENGTH), default=None)
    family_phone: Mapped[str | None] = mapped_column(String(FAMILY_PHONE_MAX_LENGTH), default=None)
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
