"""An approved exam, as S07 hands it to S09 (D200: ``ReleaseApproved``).

S07 has no tables yet, so a release comes from a JSON file. When it has, it builds the same ``ExamRelease`` and nothing
in S09 changes. The answers and the solutions travel here and nowhere else before a student submits.
"""

import html
import re
import xml.etree.ElementTree as ElementTree
from typing import Annotated, Literal, Self

from pydantic import AfterValidator, ConfigDict, Field, ValidationError, model_validator

from ..common.schemas import EncodableText, problem_in

FIGURE_MAX_BYTES = 256 * 1024
MAX_QUESTIONS = 100
MAX_DURATION_MINUTES = 300
"""Bounds on a mistake in a file, not rules of an exam."""


class ReleaseError(Exception):
    """The file is no release S09 may take."""


def _closes_its_formulas(text: str) -> str:
    if text.count("$") % 2:
        raise ValueError("a formula is not closed")

    return text


def _only_draws(svg: str) -> str:
    """Refuse a drawing that could run or fetch something. The web shows it as an image, which does neither anyway."""
    if len(svg.encode()) > FIGURE_MAX_BYTES:
        raise ValueError(f"a figure is over {FIGURE_MAX_BYTES} bytes")
    if "<!ENTITY" in svg:
        raise ValueError("a figure declares an entity")
    try:
        root = ElementTree.fromstring(svg)
    except ElementTree.ParseError as error:
        raise ValueError("a figure is not XML") from error
    if root.tag != "{http://www.w3.org/2000/svg}svg":
        raise ValueError("a figure is not SVG")
    for node in root.iter():
        if node.tag.rpartition("}")[2] in ("script", "foreignObject"):
            raise ValueError("a figure holds more than a drawing")
        for name, value in node.attrib.items():
            plain = name.rpartition("}")[2].lower()
            if plain.startswith("on") or (plain == "href" and not value.startswith("#")):
                raise ValueError("a figure points outside itself")
    if re.search(r"url\(\s*['\"]?(?!#)|@import", svg):
        raise ValueError("a figure points outside itself")

    return svg


Text = Annotated[str, Field(min_length=1, max_length=4000, pattern=r"\S"), AfterValidator(_closes_its_formulas)]
"""Arabic text with maths as LaTeX between dollar signs."""
ShortText = Annotated[str, Field(min_length=1, max_length=200, pattern=r"\S")]


class _Part(EncodableText):
    model_config = ConfigDict(extra="forbid")


class ReleasedFigure(_Part):
    svg: Annotated[str, AfterValidator(_only_draws)]
    description: ShortText | None = None
    """What a student who cannot see it is told. It must not give the answer away."""

    @property
    def words(self) -> str:
        """All that is written in it, in a comment or an attribute too."""
        return f"{html.unescape(self.svg)} {self.description or ''}"


class ReleasedOption(_Part):
    id: Annotated[str, Field(pattern=r"^[a-z0-9]{1,8}$")]
    text: Text
    why_wrong: Text | None = None
    """Shown after submission, when there is one (D125)."""


class LessonOfExam(_Part):
    book_id: Annotated[str, Field(min_length=1, max_length=40)]
    first_page: Annotated[int, Field(ge=1)]
    """The PDF sheet it starts on, as the library names a lesson."""


def _is_a_region(box: tuple[float, float, float, float]) -> tuple[float, float, float, float]:
    left, top, right, bottom = box
    if left >= right or top >= bottom:
        raise ValueError("a region has no size")

    return box


Share = Annotated[float, Field(ge=0, le=1)]
Region = Annotated[tuple[Share, Share, Share, Share], AfterValidator(_is_a_region)]


class PlaceOfQuestion(_Part):
    book_id: Annotated[str, Field(min_length=1, max_length=40)]
    page: Annotated[int, Field(ge=1)]
    """The PDF sheet, as the library names a page."""
    boxes: Annotated[list[Region], Field(max_length=10)] = []
    """Where on it: left, top, right and bottom as shares of the page, as a page record has them."""


class ReleasedQuestion(_Part):
    id: Annotated[str, Field(pattern=r"^[A-Za-z0-9_-]{1,40}$")]
    text: Text
    figure: ReleasedFigure | None = None
    options: Annotated[list[ReleasedOption], Field(min_length=2, max_length=6)]
    answer: str
    solution: Annotated[list[Text], Field(min_length=1)]
    idea: ShortText | None = None
    """What it asks about. Never on the paper: the student is to see alone which way fits (D131)."""
    lesson: LessonOfExam | None = None
    """The lesson it is from, one of the exam's. Told after the submission only (D131)."""
    place: PlaceOfQuestion | None = None
    """Where the book has it. Told after the submission only (D278)."""
    marks: Annotated[int, Field(ge=1, le=100)] = 1
    approved_by: ShortText | None = None
    """The teacher who approved it. Every question of an exam needs one (D115, D244)."""

    @model_validator(mode="after")
    def _has_one_answer(self) -> Self:
        ids = [option.id for option in self.options]
        if len(set(ids)) != len(ids):
            raise ValueError("an option is there twice")
        if self.answer not in ids:
            raise ValueError("the answer is not one of the options")
        if any(option.id == self.answer and option.why_wrong for option in self.options):
            raise ValueError("the answer is said to be wrong")

        return self

    def fields(self) -> dict[str, str]:
        """Every text of it, by name."""
        written = {
            "text": self.text,
            "figure": self.figure and self.figure.words,
            "idea": self.idea,
            **{f"solution {number}": step for number, step in enumerate(self.solution, 1)},
            **{f"option {one.id}": one.text for one in self.options},
            **{f"reason {one.id}": one.why_wrong for one in self.options},
        }

        return {name: text for name, text in written.items() if text}


class ExamRelease(_Part):
    id: Annotated[str, Field(pattern=r"^[A-Za-z0-9_-]{1,40}$")]
    title: ShortText
    subject: ShortText
    grade: Literal[11, 12]
    kind: Literal["lesson", "unit"]
    """The two of D131 that are a fixed paper. A custom exam and a simulation are put together from a stock."""
    scope: ShortText
    """What it covers, in words the student reads before starting."""
    lesson: LessonOfExam | None = None
    lessons: Annotated[list[LessonOfExam], Field(max_length=60)] = []
    """Of a unit exam: the lessons it covers, in the order of the book."""
    curriculum_version: ShortText | None = None
    """D248. Null until the books carry it too."""
    duration_minutes: Annotated[int, Field(ge=1, le=MAX_DURATION_MINUTES)]
    counted_by_school: bool = False
    """A counted school exam has no allowance for a lost connection (D130)."""
    questions: Annotated[list[ReleasedQuestion], Field(min_length=1, max_length=MAX_QUESTIONS)]

    @model_validator(mode="after")
    def _holds_together(self) -> Self:
        ids = [question.id for question in self.questions]
        if len(set(ids)) != len(ids):
            raise ValueError("a question is there twice")
        if (self.kind == "lesson") != (self.lesson is not None):
            raise ValueError("a lesson exam names its lesson, and no other does")
        if self.lesson is not None and self.lessons:
            raise ValueError("a lesson exam covers its own lesson alone")
        if len({(one.book_id, one.first_page) for one in self.lessons}) != len(self.lessons):
            raise ValueError("a lesson is there twice")
        if any(one.lesson is not None and one.lesson not in self.covers for one in self.questions):
            raise ValueError("a question is from a lesson the exam does not cover")

        return self

    @property
    def covers(self) -> list[LessonOfExam]:
        """The lessons, whichever kind of exam it is."""
        return [self.lesson] if self.lesson is not None else self.lessons

    @property
    def approved(self) -> bool:
        return all(question.approved_by for question in self.questions)

    def without_approval(self) -> Self:
        return self.model_copy(update={"questions": [one.model_copy(update={"approved_by": None}) for one in self.questions]})


def parse_release(content: bytes, name: str) -> ExamRelease:
    """
    Raises:
        ReleaseError: Something in it is not as a release must be. It says where, and repeats nothing of the exam.
    """
    try:
        return ExamRelease.model_validate_json(content)
    except ValidationError as error:
        raise ReleaseError(f"{name}: {problem_in(error)}") from None
