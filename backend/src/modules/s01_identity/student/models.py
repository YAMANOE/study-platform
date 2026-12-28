import uuid

from sqlalchemy import ForeignKey, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from ....infrastructure.database.models import TimestampMixin
from ....infrastructure.database.session import Base
from .. import SCHEMA
from .constants import DEVICE_NAME_MAX_LENGTH, FAMILY_PHONE_MAX_LENGTH


class Student(Base, TimestampMixin):
    """A student. ``id`` never changes, whatever happens to the username, phone, email or grade (D157).

    The username and password live on the login row, ``account_id``. ``family_phone`` is a way to
    reach the family: siblings share one, so it is not unique and nothing looks a student up by it.
    """

    __tablename__ = "student"
    __table_args__ = {"schema": SCHEMA}

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default_factory=uuid.uuid4, init=False)
    account_id: Mapped[int] = mapped_column(ForeignKey(f"{SCHEMA}.user.id"), unique=True)
    family_phone: Mapped[str | None] = mapped_column(String(FAMILY_PHONE_MAX_LENGTH), default=None)
    version: Mapped[int] = mapped_column(default=1)


class StudentDevice(Base, TimestampMixin):
    """A device a student registered."""

    __tablename__ = "student_device"
    __table_args__ = {"schema": SCHEMA}

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default_factory=uuid.uuid4, init=False)
    student_id: Mapped[uuid.UUID] = mapped_column(ForeignKey(f"{SCHEMA}.student.id"), index=True)
    name: Mapped[str] = mapped_column(String(DEVICE_NAME_MAX_LENGTH))
    version: Mapped[int] = mapped_column(default=1)
