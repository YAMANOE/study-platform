import uuid
from datetime import UTC, datetime
from enum import StrEnum
from typing import Any

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, String, Text, UniqueConstraint, Uuid, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from ...infrastructure.database.session import Base
from . import SCHEMA
from .question_rules import OptionsOnly, State, Stock

# ``question_id`` and ``version`` are S06's. Neither is a foreign key: a module's tables stand alone (D250).
QUESTION_ID_LENGTH = 40


def _one_of(column: str, values: type[StrEnum]) -> str:
    return f"{column} IN ({', '.join(repr(str(value)) for value in values)})"


class QuestionLoad(Base):
    """One run of the loader: which files it was given, what the checker measured on the set, and what became of it."""

    __tablename__ = "question_load"
    __table_args__ = (
        CheckConstraint(_one_of("options_only", OptionsOnly), name="options_only"),
        CheckConstraint(_one_of("stock", Stock), name="stock"),
        CheckConstraint("options_guessed <= options_tried", name="guessed"),
        {"schema": SCHEMA},
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True)
    """The operation id: a digest of everything the run decided, so the same files give the same id."""
    name: Mapped[str] = mapped_column(String(60))
    generated_hash: Mapped[str] = mapped_column(String(64))
    checked_hash: Mapped[str | None] = mapped_column(String(64))
    """Null when no checker's verdicts came with the set."""
    stock: Mapped[str] = mapped_column(String(10))
    options_only: Mapped[str] = mapped_column(String(20))
    options_guessed: Mapped[int | None]
    """How many answers a program found from the options alone."""
    options_tried: Mapped[int | None]
    report: Mapped[dict[str, Any]] = mapped_column(JSONB)
    """A ``schemas.LoadReport``."""
    loaded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default_factory=lambda: datetime.now(UTC), init=False)


class QuestionCheck(Base):
    """What one run found for one version. Kept for good: the present decision is in ``QuestionRelease``."""

    __tablename__ = "question_check"
    __table_args__ = (UniqueConstraint("question_id", "version", "load_id"), {"schema": SCHEMA})

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default_factory=uuid.uuid4, init=False)
    question_id: Mapped[str] = mapped_column(String(QUESTION_ID_LENGTH))
    version: Mapped[int]
    load_id: Mapped[uuid.UUID] = mapped_column(ForeignKey(f"{SCHEMA}.question_load.id"))
    from_checker: Mapped[bool]
    """Whether an independent checker's verdict is behind it."""
    state: Mapped[str] = mapped_column(String(20))
    reasons: Mapped[list[dict[str, Any]]] = mapped_column(JSONB)
    evidence: Mapped[dict[str, Any]] = mapped_column(JSONB)
    """A ``schemas.CheckEvidence``."""


class QuestionRelease(Base):
    """What is decided about one version now, and what it may be used for. The constraints are the gate itself."""

    __tablename__ = "question_release"
    __table_args__ = (
        CheckConstraint(_one_of("state", State), name="state"),
        CheckConstraint(_one_of("options_only", OptionsOnly), name="options_only"),
        CheckConstraint(_one_of("stock", Stock), name="stock"),
        CheckConstraint(
            "state = 'confirmed' OR NOT (allow_practice OR allow_similar OR allow_exam OR allow_mastery OR allow_unlock)",
            name="only_confirmed",
        ),
        CheckConstraint("NOT (needs_specialist AND state = 'confirmed')", name="specialist"),
        CheckConstraint("options_only = 'passed' OR NOT (allow_exam OR allow_mastery OR allow_unlock)", name="guessable"),
        CheckConstraint(
            "CASE stock WHEN 'exam' THEN NOT (allow_practice OR allow_similar) ELSE NOT allow_exam END", name="own_stock"
        ),
        CheckConstraint("(state = 'withdrawn') = (withdrawn_reason IS NOT NULL)", name="withdrawn"),
        Index("uq_question_release_current", "question_id", unique=True, postgresql_where=text("is_current")),
        {"schema": SCHEMA},
    )

    question_id: Mapped[str] = mapped_column(String(QUESTION_ID_LENGTH), primary_key=True)
    version: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)
    is_current: Mapped[bool]
    """Whether this version stands for the question. A version nobody checked does not take a checked one's place (D113)."""
    state: Mapped[str] = mapped_column(String(20))
    reasons: Mapped[list[dict[str, Any]]] = mapped_column(JSONB)
    needs_specialist: Mapped[bool]
    stock: Mapped[str] = mapped_column(String(10))
    options_only: Mapped[str] = mapped_column(String(20))
    """The set's result in the options-only gate."""
    allow_practice: Mapped[bool]
    allow_similar: Mapped[bool]
    allow_exam: Mapped[bool]
    allow_mastery: Mapped[bool]
    allow_unlock: Mapped[bool]
    decided_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    withdrawn_reason: Mapped[str | None] = mapped_column(Text, default=None)
    revision: Mapped[int] = mapped_column(default=1)
    """Goes up with every decision about this version."""


class QuestionReveal(Base):
    """Meeting the first question gives the second one's answer away (D66), as the checker found."""

    __tablename__ = "question_reveal"
    __table_args__ = (CheckConstraint("revealing_id <> revealed_id", name="two_questions"), {"schema": SCHEMA})

    revealing_id: Mapped[str] = mapped_column(String(QUESTION_ID_LENGTH), primary_key=True)
    revealed_id: Mapped[str] = mapped_column(String(QUESTION_ID_LENGTH), primary_key=True)
    load_id: Mapped[uuid.UUID] = mapped_column(ForeignKey(f"{SCHEMA}.question_load.id"))
