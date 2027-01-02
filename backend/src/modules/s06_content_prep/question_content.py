"""What a generated question is made of, before anything is said about whether a student may see it."""

import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Annotated, Any, Self

from pydantic import ConfigDict, Field, model_validator

from ..common.schemas import EncodableText
from ..s07_quality.exam_release import ReleasedFigure, Text

QUESTION_ID_MAX_LENGTH = 40
QUESTION_ID_PATTERN = r"^G[A-Z]-\d{3,6}$"
"""«GM-085»: the generator's letter for the subject, and a number."""
PATTERN_ID_PATTERN = r"^[A-Z]{2,8}(-[A-Za-z0-9.]{1,12}){1,4}$"
"""«MATH-U1-1.1»: a place in a reference bank. Strict, so that no sentence of the bank fits."""
RUN_NAME_MAX_LENGTH = 60
LABEL_MAX_LENGTH = 200
IDEA_ID_MAX_LENGTH = 50
IDEA_NAME_MAX_LENGTH = 120
OPTIONS = 4
WITHHELD = "[محجوب]"
"""A label of a question whose words may not be kept."""


class _Part(EncodableText):
    model_config = ConfigDict(extra="forbid")


class ContentOption(_Part):
    id: Annotated[str, Field(pattern=r"^[a-z]$")]
    text: Text
    why_wrong: Text | None
    """Null on the right one alone."""


class QuestionContent(_Part):
    """The question, its answer and its help. All of it is the platform's own writing."""

    stem: Text
    passage: Text | None = None
    figure: ReleasedFigure | None = None
    options: Annotated[list[ContentOption], Field(min_length=OPTIONS, max_length=OPTIONS)]
    answer: str
    solution: Annotated[list[Text], Field(min_length=1)]
    hints: Annotated[list[Text], Field(min_length=2, max_length=2)]
    """Two, and no third (D96)."""

    @model_validator(mode="after")
    def _has_one_answer(self) -> Self:
        if len({option.id for option in self.options}) != OPTIONS:
            raise ValueError("an option is there twice")
        if len({option.text.strip() for option in self.options}) != OPTIONS:
            raise ValueError("two options say the same")
        if [option.id for option in self.options if option.why_wrong is None] != [self.answer]:
            raise ValueError("every option but the answer says why it is wrong, and the answer does not")
        if self.hints[0].strip() == self.hints[1].strip():
            raise ValueError("the second hint is the first")

        return self

    def fields(self) -> dict[str, str]:
        """Every text of it, by the name a checker gives it."""
        written = {
            "stem": self.stem,
            "passage": self.passage,
            "figure": self.figure and self.figure.words,
            **{f"solution {number}": step for number, step in enumerate(self.solution, 1)},
            **{f"hint {number}": hint for number, hint in enumerate(self.hints, 1)},
            **{f"option {one.id}": one.text for one in self.options},
            **{f"reason {one.id}": one.why_wrong for one in self.options},
        }

        return {name: text for name, text in written.items() if text}


class ProtectedPlace(_Part):
    """Where a page shows a verse or a hadith. The picture is what a student is shown, and never typed words."""

    page: Annotated[int, Field(ge=1)]
    element: Annotated[str, Field(max_length=200)] | None = None
    boxes: list[tuple[float, float, float, float]] = []
    """Fractions of the page."""


@dataclass(frozen=True)
class Candidate:
    """A version of a question on its way in, checked for its form alone."""

    question_id: str
    book_id: str
    lesson_first_page: int
    pages: list[int]
    elements: list[str]
    path: int
    position: int
    pattern_ids: list[str]
    skill: str
    difficulty: str
    needs_diacritics: bool
    content: QuestionContent | None
    protected_place: ProtectedPlace | None
    activity_page: int
    repair: Any = None

    @property
    def activity_id(self) -> str:
        return f"{self.book_id}/p{self.activity_page:03d}/bank.{self.question_id.lower().replace('-', '.')}"


@dataclass(frozen=True)
class Placed:
    """Where a version stands, without what it says."""

    question_id: str
    version: int
    activity_id: str
    book_id: str
    lesson_first_page: int
    path: int
    position: int
    pattern_ids: Sequence[str]
    skill: str
    difficulty: str
    run_id: uuid.UUID

    @property
    def order(self) -> tuple[int, int, int, str]:
        """The order questions are met in (D66): by lesson, then the teacher's sequence, then the additions."""
        return self.lesson_first_page, self.path, self.position, self.question_id


@dataclass(frozen=True)
class Stored:
    """A version with what it says."""

    placed: Placed
    pages: list[int]
    content: QuestionContent | None
    protected_place: ProtectedPlace | None
