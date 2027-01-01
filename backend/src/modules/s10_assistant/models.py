import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, String, Text, UniqueConstraint, Uuid
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from ...infrastructure.database.session import Base
from ..s05_library.constants import ACTIVITY_ID_MAX_LENGTH, BOOK_ID_MAX_LENGTH
from . import SCHEMA
from .constants import SUBJECT_MAX_LENGTH

# ``student_id`` is S01's, book, page and activity are S05's. None is a foreign key: a module's tables stand alone (D250).


class Conversation(Base):
    """A student's conversation. Deleting it deletes what was said in it."""

    __tablename__ = "conversation"
    __table_args__ = (
        CheckConstraint("mode IN ('ask', 'explain_back')", name="mode"),
        CheckConstraint("activity_id IS NULL OR pdf_page IS NOT NULL", name="activity_on_page"),
        CheckConstraint("(book_id IS NULL) = (pdf_page IS NULL)", name="page_in_book"),
        Index("ix_conversation_student_id", "student_id", "last_message_at"),
        {"schema": SCHEMA},
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default_factory=uuid.uuid4, init=False)
    student_id: Mapped[uuid.UUID] = mapped_column(Uuid)
    mode: Mapped[str] = mapped_column(String(20))
    book_id: Mapped[str | None] = mapped_column(String(BOOK_ID_MAX_LENGTH), default=None)
    pdf_page: Mapped[int | None] = mapped_column(default=None)
    activity_id: Mapped[str | None] = mapped_column(String(ACTIVITY_ID_MAX_LENGTH), default=None)
    """Where the student was when it was last about a place."""
    view: Mapped[str | None] = mapped_column(String(20), default=None)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default_factory=lambda: datetime.now(UTC))
    last_message_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default_factory=lambda: datetime.now(UTC))


class Message(Base):
    __tablename__ = "message"
    __table_args__ = (
        UniqueConstraint("conversation_id", "position"),
        CheckConstraint("author IN ('student', 'assistant')", name="author"),
        CheckConstraint("state IN ('pending', 'done', 'stopped', 'failed')", name="state"),
        Index("ix_message_student_activity", "student_id", "activity_id"),
        {"schema": SCHEMA},
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default_factory=uuid.uuid4, init=False)
    conversation_id: Mapped[uuid.UUID] = mapped_column(ForeignKey(f"{SCHEMA}.conversation.id", ondelete="CASCADE"))
    student_id: Mapped[uuid.UUID] = mapped_column(Uuid)
    position: Mapped[int]
    author: Mapped[str] = mapped_column(String(10))
    operation_id: Mapped[uuid.UUID] = mapped_column(Uuid)
    """The request that asked. The question and its answer carry the same."""
    kind: Mapped[str | None] = mapped_column(String(20), default=None)
    state: Mapped[str] = mapped_column(String(10), default="done")
    text: Mapped[str] = mapped_column(Text, default="")
    """Empty for the student's words when they told of a danger to themselves (D246)."""
    book_id: Mapped[str | None] = mapped_column(String(BOOK_ID_MAX_LENGTH), default=None)
    pdf_page: Mapped[int | None] = mapped_column(default=None)
    activity_id: Mapped[str | None] = mapped_column(String(ACTIVITY_ID_MAX_LENGTH), default=None)
    asked: Mapped[dict[str, Any]] = mapped_column(JSONB, default_factory=dict)
    """Of a question: the view, the selection and whether to answer without the memory."""
    more: Mapped[dict[str, Any]] = mapped_column(JSONB, default_factory=dict)
    """Of an answer: a ``schemas.AnswerParts``."""
    error: Mapped[str | None] = mapped_column(String(40), default=None)
    """Why there is no answer, or why the model's was refused and another stands here. For the owners, and never sent."""
    call_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, default=None)
    """The call of S12 behind it."""
    reservation_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, default=None)
    """The unit S04 holds, until the student has the answer (D207)."""
    stop_asked: Mapped[bool] = mapped_column(default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default_factory=lambda: datetime.now(UTC))
    begun_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default_factory=lambda: datetime.now(UTC))
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)


class Preference(Base):
    """One way of explaining the student asked for, in one subject (D136). Forgetting it deletes the row."""

    __tablename__ = "preference"
    __table_args__ = (
        CheckConstraint("lasting = (until IS NULL)", name="until"),
        {"schema": SCHEMA},
    )

    student_id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True)
    subject: Mapped[str] = mapped_column(String(SUBJECT_MAX_LENGTH), primary_key=True)
    """A subject's title, or ``*`` where the student chose every subject."""
    key: Mapped[str] = mapped_column(String(20), primary_key=True)
    lasting: Mapped[bool] = mapped_column(primary_key=True)
    """False is a passing wish. It stands beside the lasting one and changes nothing in it."""
    value: Mapped[str] = mapped_column(String(20))
    """One of a closed list: never the student's own words."""
    source: Mapped[str] = mapped_column(String(10))
    set_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)


class HeldQuestion(Base):
    """A question whose reference failed the student, and the way back to it once it is mended (D137)."""

    __tablename__ = "held_question"
    __table_args__ = (
        UniqueConstraint("student_id", "activity_id"),
        CheckConstraint("reason IN ('missing', 'conflict', 'unsettled')", name="reason"),
        {"schema": SCHEMA},
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default_factory=uuid.uuid4, init=False)
    student_id: Mapped[uuid.UUID] = mapped_column(Uuid)
    activity_id: Mapped[str] = mapped_column(String(ACTIVITY_ID_MAX_LENGTH))
    book_id: Mapped[str] = mapped_column(String(BOOK_ID_MAX_LENGTH))
    pdf_page: Mapped[int]
    page_version: Mapped[int]
    solution_version: Mapped[int]
    """0 where there was none. A later version of either is what «mended» means."""
    reason: Mapped[str] = mapped_column(String(10))
    held_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
