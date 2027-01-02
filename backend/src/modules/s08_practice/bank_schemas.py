"""Practice on the platform's own questions. ``docs/api-question-bank.md`` is the contract."""

import uuid
from typing import Annotated, Literal

from pydantic import BaseModel, Field

from ..common.pagination import MAX_INTEGER_ID
from ..s07_quality.exam_release import ReleasedFigure
from .schemas import Asked, BookId, HintRead


class BankLesson(Asked):
    book_id: BookId
    first_page: Annotated[int, Field(ge=1, le=MAX_INTEGER_ID)]
    """The sheet the lesson starts on, as the library lists it."""


class BankNext(BankLesson):
    skip: bool = False
    """Go past the question that is open. It is no mistake, and it can come back later (D141)."""


class OnAttempt(Asked):
    attempt_id: uuid.UUID


class BankAnswer(OnAttempt):
    option: Annotated[str, Field(pattern=r"^[a-z]$")]


class BankHintOpen(OnAttempt):
    level: Literal[1, 2]
    """There is no third (D96)."""


class BankOption(BaseModel):
    id: str
    text: str


class WhyWrong(BaseModel):
    option: str
    text: str


class BankSolution(BaseModel):
    label: str
    """«حلّ المنصة» (D256)."""
    answer: str
    steps: list[str]
    why_wrong: list[WhyWrong]
    """For every wrong option. The student's own is ``last_option``: it is shown first, the others when asked (D99)."""
    pages: list[int]
    """The sheets of the book it rests on."""


class BankQuestion(BaseModel):
    """The question as this student has it. Until they open the solution, nothing here says which option is right."""

    attempt_id: uuid.UUID
    activity_id: str
    book_id: str
    first_page: int
    stem: str
    passage: str | None
    figure: ReleasedFigure | None
    options: list[BankOption]
    seen_before: bool
    """The student had this question before: show it as a review, and not as a new one (D75)."""
    hints_prepared: int
    hints: list[HintRead]
    """The ones the student opened."""
    tries: int
    last_option: str | None
    correct: bool | None
    """Whether the last answer was right. Null before the first."""
    finished: bool
    solution: BankSolution | None
    """Null until the student opens it."""


class BankNextRead(BaseModel):
    question: BankQuestion | None
    """Null when the student solved every question of the lesson lately."""


class BankOverview(BankLesson):
    questions: int
    """How many the lesson has to practise on."""
    tried: int
    solved: int
