"""What exams accept and answer. ``docs/api-exams.md`` is the contract."""

import uuid
from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

from ..common.schemas import EncodableText
from .constants import EXAM_ID_MAX_LENGTH, HELP_CLOSED, MAX_SEQUENCE, OPTION_ID_MAX_LENGTH, QUESTION_ID_MAX_LENGTH

ExamId = Annotated[str, Field(pattern=r"^[A-Za-z0-9_-]+$", max_length=EXAM_ID_MAX_LENGTH)]
QuestionId = Annotated[str, Field(pattern=r"^[A-Za-z0-9_-]+$", max_length=QUESTION_ID_MAX_LENGTH)]
OptionId = Annotated[str, Field(pattern=r"^[a-z0-9]+$", max_length=OPTION_ID_MAX_LENGTH)]


class Asked(EncodableText):
    model_config = ConfigDict(extra="forbid")


class Figure(BaseModel):
    svg: str
    description: str | None


class PaperOption(BaseModel):
    id: str
    text: str


class PaperQuestion(BaseModel):
    """A question as the student sees it before submitting. It has no field that could carry an answer."""

    model_config = ConfigDict(extra="forbid")

    id: str
    text: str
    figure: Figure | None
    options: list[PaperOption]
    marks: int


class LessonRef(BaseModel):
    book_id: str
    first_page: int


class PlaceRef(BaseModel):
    book_id: str
    page: int
    boxes: list[tuple[float, float, float, float]]
    """Shares of the page: left, top, right, bottom. Empty when the release names the page alone."""


class QuestionKey(BaseModel):
    """What the student sees of a question after submitting."""

    model_config = ConfigDict(extra="forbid")

    answer: str
    solution: list[str]
    why_wrong: dict[str, str]
    idea: str | None
    lesson: LessonRef | None = None
    place: PlaceRef | None = None


class Receipt(BaseModel):
    receipt_id: uuid.UUID
    attempt_id: uuid.UUID
    submitted_at: datetime
    submitted_by: Literal["student", "time"]
    answered: int
    question_count: int


class RunningExam(BaseModel):
    """Why help is closed, and the attempt to go back to."""

    attempt_id: uuid.UUID
    message: str = HELP_CLOSED


class RunningSummary(BaseModel):
    """Where a running attempt stands for whoever looks at the list. Nothing of the paper."""

    remaining_ms: int
    """Of the time that would be left when this device went on with it now."""
    ends_at: datetime
    """When it ends if nothing stops the clock from now on."""
    stopped_by_fault: bool
    answered: int
    other_device: bool
    """This device may not go on with it before the attempt is moved here (D160)."""


class AttemptSummary(BaseModel):
    id: uuid.UUID
    state: Literal["in_progress", "submitted"]
    started_at: datetime
    submitted_at: datetime | None
    score: int | None
    percentage: int | None
    running: RunningSummary | None = None


class ExamRead(BaseModel):
    """What a student knows before starting (D131)."""

    id: str
    title: str
    subject: str
    grade: int
    kind: Literal["lesson", "unit"]
    scope: str
    lesson: LessonRef | None
    lessons: list[LessonRef]
    """What it covers, in the order of the book. Empty when the release did not say."""
    curriculum_version: str | None
    duration_minutes: int
    question_count: int
    total_marks: int
    counted_by_school: bool
    outage_allowance_seconds: int
    review_status: Literal["unreviewed", "reviewed"]
    attempt: AttemptSummary | None


class ExamList(BaseModel):
    exams: list[ExamRead]


class ClockRead(BaseModel):
    remaining_ms: int
    ends_at: datetime
    """When the time ends if nothing stops the clock from now on."""
    allowance_left_ms: int
    stopped_by_fault: bool
    """The clock stands still for a fault of the platform."""
    contact_every_ms: int


class StoredAnswer(BaseModel):
    question_id: str
    option_id: str | None
    sequence: int
    saved_at: datetime | None
    marked: bool


class AttemptStatus(BaseModel):
    """Where the attempt stands. Exactly one of ``clock`` and ``receipt`` is there."""

    id: uuid.UUID
    exam_id: str
    state: Literal["in_progress", "submitted"]
    clock: ClockRead | None
    receipt: Receipt | None


class AttemptRead(AttemptStatus):
    title: str
    subject: str
    kind: Literal["lesson", "unit"]
    counted_by_school: bool
    questions: list[PaperQuestion]
    """Empty once submitted: the review has them."""
    answers: list[StoredAnswer]


class AttemptRef(Asked):
    """The attempt of the address, as part of what an operation id remembers."""

    attempt_id: uuid.UUID


class StartRef(Asked):
    exam_id: ExamId


class Started(BaseModel):
    attempt_id: uuid.UUID


class PresenceWrite(Asked):
    away: bool = False
    viewing: QuestionId | None = None


class AnswerWrite(Asked):
    question_id: QuestionId
    option_id: OptionId
    sequence: Annotated[int, Field(ge=1, le=MAX_SEQUENCE)]


class MarkWrite(Asked):
    question_id: QuestionId
    marked: bool


class AnswerOf(AnswerWrite, AttemptRef):
    pass


class MarkOf(MarkWrite, AttemptRef):
    pass


class Change(BaseModel):
    option_id: str
    saved_at: datetime


class ReviewedQuestion(PaperQuestion):
    option_id: str | None
    """The answer handed in. Null when the question was left blank."""
    outcome: Literal["correct", "wrong", "blank"]
    answer: str
    solution: list[str]
    why_wrong: str | None
    """Of the option the student chose."""
    idea: str | None
    lesson: LessonRef | None
    """The lesson it is from, when the release said (never on the paper: D131)."""
    place: PlaceRef | None
    """The book and the sheet it is on, when the release said (never on the paper: D278)."""
    spent_seconds: int
    changes: list[Change]
    """Every confirmed choice, the first one first."""


class ResultRead(BaseModel):
    exam_id: str
    title: str
    subject: str
    kind: Literal["lesson", "unit"]
    review_status: Literal["unreviewed", "reviewed"]
    started_at: datetime
    receipt: Receipt
    score: int
    total_marks: int
    percentage: int
    correct: int
    wrong: int
    blank: int
    questions: list[ReviewedQuestion]
