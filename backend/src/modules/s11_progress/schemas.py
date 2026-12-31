"""What progress accepts and answers. ``docs/api-progress.md`` is the contract."""

import uuid
from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

from ..common.schemas import EncodableText
from ..s09_exams.schemas import ReviewedQuestion
from .constants import NOTE_MAX_LENGTH
from .mastery import Category


class Tally(BaseModel):
    correct: int = 0
    wrong: int = 0
    blank: int = 0


class LessonPlace(BaseModel):
    """A lesson the library knows, so its page can be opened."""

    book_id: str
    first_page: int
    lesson_number: str | None
    lesson_name: str | None
    unit_number: str | None
    unit_name: str | None


class ExamOnRecord(Tally):
    attempt_id: uuid.UUID
    exam_id: str
    title: str
    kind: Literal["lesson", "unit"]
    scope: str
    submitted_at: datetime
    score: int
    total_marks: int


class IdeaTry(BaseModel):
    """One question that asked about the idea and was answered. In an exam it is always answered alone (D131)."""

    attempt_id: uuid.UUID
    exam_title: str
    question_number: int
    submitted_at: datetime
    outcome: Literal["correct", "wrong"]


class IdeaRecord(Tally):
    idea: str
    tries: list[IdeaTry] = []
    """In the order they were handed in. A question left blank is counted and is no try (D141)."""


class LessonRecord(Tally):
    """The answers are those of the lesson's own exams. A question of a unit exam names no lesson."""

    lesson: LessonPlace
    hints: int = 0
    """Questions and examples where a hint was opened. No proof of weakness (D100)."""
    solutions: int = 0
    ideas: list[str] = []
    """The ideas its own exams asked about, as ``SubjectRecord.ideas`` names them. Not every idea of the lesson (D86)."""


class SubjectRecord(Tally):
    subject: str
    grade: int
    without_idea: int = 0
    """Questions whose content names no idea. They are in the counts and under no idea."""
    exams: list[ExamOnRecord] = []
    """The last one submitted first."""
    ideas: list[IdeaRecord] = []
    lessons: list[LessonRecord] = []


class ProgressRecord(BaseModel):
    subjects: list[SubjectRecord]


CardState = Literal["active", "reviewed"]


class Occurrence(BaseModel):
    attempt_id: uuid.UUID
    exam_title: str
    question_id: str
    question_number: int
    submitted_at: datetime


class MistakeRead(BaseModel):
    """A card of «دفتر أخطائي» (D141)."""

    id: uuid.UUID
    subject: str
    grade: int
    idea: str | None
    cause: str | None
    """Null while no attempt proves one. It is never guessed from an option."""
    state: CardState
    reviewed_at: datetime | None
    """When a new question on the same idea was solved alone."""
    note: str | None
    lesson: LessonPlace | None
    scope: str
    """What the exam covers, in its own words."""
    occurrences: list[Occurrence]
    """The last one first."""


class LessonOption(BaseModel):
    subject: str
    lesson: LessonPlace


class MistakeList(BaseModel):
    active: int
    reviewed: int
    """Both of the whole notebook, whatever the filter."""
    subjects: list[str]
    lessons: list[LessonOption]
    """What there is to filter by."""
    mistakes: list[MistakeRead]


class MistakeDetail(MistakeRead):
    question: ReviewedQuestion
    """The last occurrence as it was on the paper, with the answer, the solution and the student's choice."""
    review_status: Literal["unreviewed", "reviewed"]
    """Whether a teacher approved the exam it comes from."""


class NoteWrite(EncodableText):
    model_config = ConfigDict(extra="forbid")

    note: Annotated[str, Field(max_length=NOTE_MAX_LENGTH)]
    """Empty takes the note away."""


class CardRef(EncodableText):
    model_config = ConfigDict(extra="forbid")

    card_id: uuid.UUID


class NoteOf(NoteWrite, CardRef):
    pass


class IdeaStanding(Tally):
    idea: str
    category: Category | None
    """Null until a method is chosen."""
    last_tried_at: datetime | None
    open_mistakes: int


class ReadinessBoard(BaseModel):
    method: str | None
    """The one that judged. Null while none is chosen, and then no idea has a category."""
    subject: str
    grade: int
    ideas: list[IdeaStanding]
    """Only those the student met. The ideas of a scope they never tried need the curriculum map (D86)."""
