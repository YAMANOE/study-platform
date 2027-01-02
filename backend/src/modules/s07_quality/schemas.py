"""What the loader reports and what an operator reads. ``docs/api-question-bank.md`` is the contract."""

import uuid
from datetime import datetime
from typing import Annotated, Any

from pydantic import BaseModel, ConfigDict, Field

from ..common.schemas import EncodableText
from ..s06_content_prep.question_content import ProtectedPlace, QuestionContent
from .question_rules import Grant, OptionsOnly, Reason, State, Stock, Use


class ReasonRead(BaseModel):
    reason: Reason
    detail: str | None = None


class CheckEvidence(BaseModel):
    """What the checker measured on one question, as far as it said. Its proofs quote the book, and stay outside."""

    answers_agree: bool | None = None
    guessed_from_options: bool | None = None
    answerable_without_book: bool | None = None
    wording_cleared: list[str] = []
    """Digests of what looked like words of a verse or a hadith, and is none as the checker says."""


class LedgerLine(BaseModel):
    """The line of the ledger a load relied on."""

    generator_agent: str
    checker_agent: str
    recorded_by: str
    line_sha256: str
    ledger_sha256: str


class Refused(BaseModel):
    """A record that was not stored at all."""

    question_id: str
    code: str
    detail: str


class NotAsChecked(BaseModel):
    """A question the checker confirmed and the gate did not."""

    question_id: str
    state: State
    reasons: list[ReasonRead]


class LoadReport(BaseModel):
    operation_id: uuid.UUID
    name: str
    subject: list[str]
    read: int
    refused: list[Refused]
    states: dict[State, int]
    """Of the questions in this set that were stored, as they stand after the load."""
    reasons: dict[Reason, int]
    uses: dict[Use, int]
    added: int
    new_versions: int
    unchanged: int
    decided: int
    """How many decisions this run made or changed."""
    waiting_versions: list[str]
    """Changed questions with no verdict of their own yet. The version before stays in place."""
    checker_confirmed: int
    """How many of the set's questions the checker confirmed."""
    confirmed_and_not_released: list[NotAsChecked]
    grant: Grant = Grant.PRACTICE_ONLY
    """What the ledger lets the set be used for. Reports from before the ledger say nothing."""
    ledger: LedgerLine | None = None
    held_for_wording: list[str] = []
    """Questions students had until now, in whose words a verse or a hadith was found or is suspected."""
    options_only: OptionsOnly
    options_guessed: int | None
    options_tried: int | None
    scripture_digests: int = 0
    """How many digests of what the books quote the words were compared with. Reports from before them have none."""
    protected_passages: int
    """How many verses and hadiths of the page records the words were compared with."""
    repeated: bool = False
    """The same files were loaded before, and this run changed nothing."""


class LessonCount(BaseModel):
    book_id: str
    subject: str
    grade: int
    unit_number: str | None
    lesson_number: str | None
    lesson_name: str | None
    first_page: int
    total: int
    states: dict[State, int]
    uses: dict[Use, int]


class BankCounts(BaseModel):
    lessons: list[LessonCount]


class QuestionLine(BaseModel):
    question_id: str
    version: int
    book_id: str
    first_page: int
    skill: str
    difficulty: str
    pattern_ids: list[str]
    state: State
    reasons: list[ReasonRead]
    stock: Stock
    options_only: OptionsOnly
    uses: list[Use]


class QuestionLines(BaseModel):
    questions: list[QuestionLine]


class VersionRead(QuestionLine):
    is_current: bool
    run: str
    decided_at: datetime
    withdrawn_reason: str | None
    pages: list[int]
    protected_place: ProtectedPlace | None
    content: QuestionContent | None


class QuestionHistory(BaseModel):
    question_id: str
    versions: list[VersionRead]
    """The newest first."""


class LoadLine(BaseModel):
    loaded_at: datetime
    report: LoadReport


class LoadList(BaseModel):
    loads: list[LoadLine]


class WithdrawQuestion(EncodableText):
    model_config = ConfigDict(extra="forbid")

    reason: Annotated[str, Field(min_length=1, max_length=500, pattern=r"\S")]


def as_reasons(stored: list[dict[str, Any]]) -> list[ReasonRead]:
    return [ReasonRead.model_validate(one) for one in stored]
