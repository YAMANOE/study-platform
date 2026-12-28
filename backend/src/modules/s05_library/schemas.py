"""What the library answers. ``docs/api-library.md`` is the contract."""

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict

ReviewStatus = Literal["unreviewed", "reviewed"]


class BookRead(BaseModel):
    id: str
    title: str
    kind: Literal["student_book", "workbook"]
    grade: int
    semester: int
    page_count: int
    pages_available: tuple[int, int]
    """First and last page with a record. There can be gaps between them."""
    review_status: ReviewStatus


class BookList(BaseModel):
    books: list[BookRead]


class PageLesson(BaseModel):
    lesson_number: str | None
    lesson_name: str | None
    first_page: int
    last_page: int


class LessonRead(PageLesson):
    unit_number: str | None
    unit_name: str | None
    prepared: bool
    """Whether every page from the first to the last has a record."""


class LessonList(BaseModel):
    lessons: list[LessonRead]


class ElementRead(BaseModel):
    """One element of a page.

    The first group is on every element, null where it does not apply. The second is sent only on the types that
    have it. A field of the page record that is not named here is not sent: that is what keeps the reader's
    working data (anchors, text-layer strings, how a position was found) away from the student.
    """

    model_config = ConfigDict(extra="ignore")

    id: str
    parent_id: str | None
    type: str
    reading_order: int
    bbox: tuple[float, float, float, float]
    text: str
    segments: list[dict[str, Any]]
    printed_label: str | None
    number: str | None
    step_number: int | None
    reason: str | None
    result: str | None
    label: str | None
    unresolved: str | None

    # heading
    level: int | None = None
    governs: list[str] | None = None
    # paragraph
    role: str | None = None
    # definition_law
    name: str | None = None
    conditions: list[str] | None = None
    domain: list[str] | None = None
    symbols: list[str] | None = None
    exceptions: list[str] | None = None
    # equation
    latex: str | None = None
    # table
    direction: str | None = None
    cells: list[dict[str, Any]] | None = None
    units: list[str] | None = None
    footnotes: list[str] | None = None
    # figure and figure_part
    figure_kind: str | None = None
    title: str | None = None
    legend: str | None = None
    axes: list[str] | None = None
    scale: str | None = None
    visible_relations: list[str] | None = None
    part_kind: str | None = None
    # example
    givens: list[str] | None = None
    required: list[str] | None = None
    # solution_step
    method: int | None = None
    reason_segments: list[dict[str, Any]] | None = None
    reason_bbox: tuple[float, float, float, float] | None = None
    # practice
    shared_content: list[str] | None = None


class RelationRead(BaseModel):
    type: str
    source: str
    target: str


class PageRead(BaseModel):
    book_id: str
    page: int
    printed_page_number: str | None
    width: int
    height: int
    image_url: str
    previous_page: int | None
    next_page: int | None
    lesson: PageLesson | None
    review_status: ReviewStatus
    elements: list[ElementRead]
    relations: list[RelationRead]
