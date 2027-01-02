"""What the library answers. ``docs/api-library.md`` is the contract."""

from typing import Annotated, Any, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from ..common.schemas import EncodableText
from ..s01_identity.study_field.plan import Exam
from ..s09_exams.schemas import RunningExam

ReviewStatus = Literal["unreviewed", "reviewed"]


class TrialLesson(BaseModel):
    """The lesson of the subject that is open without a plan or consent (D238, D246)."""

    first_page: int
    last_page: int


class BookRead(BaseModel):
    id: str
    title: str
    kind: Literal["student_book", "workbook"]
    grade: int
    semester: int
    page_count: int
    pages_available: tuple[int, int]
    """First and last page with a record. There can be gaps between them."""
    pages_prepared: int
    """How many pages have a record."""
    review_status: ReviewStatus
    trial_lesson: TrialLesson | None
    """Null when the subject's trial lesson is in another book, or none is chosen yet."""
    cover_url: str | None = None
    """Null when the library has no cover of it."""


class BookList(BaseModel):
    books: list[BookRead]


class SubjectRead(BaseModel):
    title: str
    exam: Exam | None
    """What the ministry's exam does with it in the student's field. Null where that is not known."""
    books: list[BookRead]
    """Empty while none of its books is prepared."""


class SubjectList(BaseModel):
    complete: bool
    """Whether these are all the subjects of the student's field. False: only the grade's subjects that have a book."""
    subjects: list[SubjectRead]


class CoverRead(BaseModel):
    book_id: str
    cover_url: str


class CoverList(BaseModel):
    covers: list[CoverRead]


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


class OtherPart(BaseModel):
    """Pages in no lesson: a unit's opening or its test, what the workbook prepares a unit with, an appendix."""

    unit_number: str | None
    unit_name: str | None
    """Null, with the number, for what belongs to no unit."""
    title: str | None
    """The heading printed over the pages. Null where that is the unit's own: they are its opening."""
    first_page: int
    last_page: int


class LessonList(BaseModel):
    lessons: list[LessonRead]
    other_parts: list[OtherPart]


class PreparedPage(BaseModel):
    page: int
    printed_page_number: str | None


class PreparedPageList(BaseModel):
    pages: list[PreparedPage]


class PageName(PreparedPage):
    """What a student knows a page by."""

    lesson_name: str | None


class LessonActivity(BaseModel):
    """Something to work on in a lesson: a solved example, a numbered part of one, or a question left unsolved."""

    activity_id: str
    page: int
    kind: Literal["example", "question"]
    label: str | None
    """The words printed over it, or else the heading it stands under."""
    number: str | None
    """As printed: a question's, or that of a numbered part of an example."""
    box: tuple[float, float, float, float]
    """Where it is on its page, in fractions of it."""


Printed = Annotated[str, Field(min_length=1)]


class SolutionStep(EncodableText):
    model_config = ConfigDict(extra="forbid")

    index: Annotated[int, Field(ge=1)]
    text: Printed
    reason: Printed | None = None


class Solution(EncodableText):
    """The solution shown under an unsolved question: what the loader accepts, stores and the page sends."""

    model_config = ConfigDict(extra="forbid")

    source: Literal["teacher_guide", "platform"]
    source_reference: Printed | None = None
    result: Printed | None = None
    steps: list[SolutionStep] = []
    platform_explanation: list[SolutionStep] | None = None
    """The platform's own steps beside a guide that gives less, shown apart and never as the guide's (D98)."""

    @model_validator(mode="after")
    def _holds_together(self) -> Self:
        if self.result is None and not self.steps:
            raise ValueError("a solution needs a result or steps")
        if self.source == "teacher_guide" and self.source_reference is None:
            raise ValueError("a teacher's guide solution names its place in the guide")
        if self.source == "platform" and self.platform_explanation is not None:
            raise ValueError("the steps of a platform solution belong in steps")
        for steps in (self.steps, self.platform_explanation or []):
            if [step.index for step in steps] != list(range(1, len(steps) + 1)):
                raise ValueError("steps are numbered from 1 without gaps")

        return self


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
    line_boxes: list[tuple[float, float, float, float]] | None = None
    """Sent only on an element that has them: one box for each printed line, from the top, inside ``bbox``."""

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
    # question
    solution: Solution | None = None


class RelationRead(BaseModel):
    type: str
    source: str
    target: str


Span = tuple[float, float]


class LayoutRow(BaseModel):
    """Examples and questions that share an opening above them and one below. All numbers are fractions of the page."""

    above: Span
    """The blank rows over them, from the first to the last: the page is cut at the last."""
    below: Span
    """And under them: the page is cut at the first."""
    frame: float | None
    """Where the side of a frame crosses the opening, at their right."""
    stacked: bool
    """Whether they stand one under the other, or partly, and not side by side."""
    units: list[str]
    """Element ids, from the left, or from the top when stacked."""


class LayoutColumn(BaseModel):
    left: float
    right: float
    rows: "list[LayoutRow | LayoutSplit]"


class LayoutSplit(BaseModel):
    """A part of the page with no blank row across it, which opens in columns."""

    top: float
    bottom: float
    columns: list[LayoutColumn]
    """From the right, as the page is read."""


class LayoutPart(BaseModel):
    """A piece of the page as it is read larger on a phone."""

    box: tuple[float, float, float, float]
    side: Literal["right", "left", "middle"]
    unit: str | None
    """The example or question it is, with its buttons."""


class LayoutFigure(BaseModel):
    id: str
    cut: float
    """A blank row under it, for the list of its parts."""


class PageLayout(BaseModel):
    """Where the page may open so that nothing lies on its print, worked out from its picture (D257)."""

    model_config = ConfigDict(extra="ignore")

    rows: "list[LayoutRow | LayoutSplit]"
    """From the top."""
    parts: list[LayoutPart]
    """In reading order."""
    figures: list[LayoutFigure]
    """The ones whose parts have names."""


class ContentsLine(BaseModel):
    """A printed line of the book's own contents page. Boxes are fractions of that page."""

    kind: Literal["unit", "lesson", "part"]
    label: str | None
    """«الوحدة 3» or «الدرس 1», as printed."""
    title: str
    printed_page_number: str | None
    """Null where the line prints none: a unit's name over its lines."""
    page: int | None
    """The sheet it opens, or null while that one is not prepared."""
    first_page: int | None
    """The sheet its lesson starts on, where the library knows the lesson."""
    unit: int
    """Which unit of the page it stands under, from 0. The lines before the first are 0 too."""
    words: tuple[float, float, float, float]
    number: Span | None
    """The left and right edge of the page number, where dots lead to it."""


class ContentsPage(PreparedPage):
    width: int
    height: int
    image_url: str
    image_widths: list[int]
    lines: list[ContentsLine]


class BookContents(BaseModel):
    pages: list[ContentsPage]
    """Empty when the book has none that is prepared and could be read line by line."""


class LessonPicture(PreparedPage):
    """A page of a lesson as a picture, to be shown small or cut."""

    width: int
    height: int
    image_url: str
    image_widths: list[int]


class LawExample(BaseModel):
    activity_id: str
    page: int
    label: str
    """As printed: «مثال 1»."""


class LessonLaw(BaseModel):
    """A rule, a theorem or a definition the lesson prints in a box of its own."""

    id: str
    page: int
    label: str
    """The word printed over it: «نظرية»."""
    name: str | None
    """Its printed name, with formulas between dollar signs."""
    box: tuple[float, float, float, float]
    example: LawExample | None
    """The first example that begins after it in the lesson."""


class LessonCheck(BaseModel):
    """A box of the lesson the book prints for the student to check themselves: «اختبر نفسك» (D255)."""

    id: str
    page: int
    label: str
    """As this book prints it: «أتحقَّق من فهمي»."""
    box: tuple[float, float, float, float]
    questions: list[str]
    """The ids of the questions to solve in it, in reading order."""


class LessonParts(BaseModel):
    book_id: str
    first_page: int
    last_page: int
    pages: list[LessonPicture]
    """The prepared ones."""
    laws: list[LessonLaw]
    checks: list[LessonCheck]


class PageRead(BaseModel):
    book_id: str
    page: int
    printed_page_number: str | None
    width: int
    height: int
    image_url: str
    image_widths: list[int]
    """What ``?width=`` on the image address can choose from, in pixels. The last is the page's own."""
    previous_page: int | None
    next_page: int | None
    lesson: PageLesson | None
    review_status: ReviewStatus
    elements: list[ElementRead]
    relations: list[RelationRead]
    layout: PageLayout | None
    """Null only when the picture itself cannot be read."""
    help_closed: RunningExam | None = None
    """The exam under way, for which ``solution`` is null on every question of the page. Null when none is."""

    def with_help_closed(self, exam: RunningExam | None) -> Self:
        """The page as it is sent: ``exam`` always named, and no loaded solution while there is one."""
        self.help_closed = exam
        if exam is not None:
            for element in self.elements:
                if element.type == "question":
                    element.solution = None

        return self


class ExplanationQuestion(BaseModel):
    """A numbered question of the activity, as printed."""

    id: str
    number: str | None
    text: str
    result: str | None


class ExplanationStep(BaseModel):
    """A step the book prints, with the reason it prints beside it."""

    id: str
    question_id: str | None
    """The question it solves. Null when the example has no numbered questions."""
    index: int
    text: str
    reason: str | None
    unresolved: str | None
    start_ms: int
    end_ms: int


class ExplanationRead(BaseModel):
    activity_id: str
    """Where the activity starts: the id its position and its sheet are kept under."""
    status: Literal["board_draft", "published", "not_prepared"]
    not_prepared_reason: Literal["no_steps", "page_missing"] | None = None
    version: int | None = None
    review_status: ReviewStatus | None = None
    duration_ms: int | None = None
    question: str | None = None
    has_voice: bool = False
    video_url: str | None = None
    """The recorded explanation (D254, D269). Null while none is made: the steps are then played in its place. ``start_ms``
    of a step is a time in the recording, and ``duration_ms`` its length."""
    captions_url: str | None = None
    """WebVTT of what is said in ``video_url``, where there is one."""
    questions: list[ExplanationQuestion] = []
    steps: list[ExplanationStep] = []
    result: str | None = None
