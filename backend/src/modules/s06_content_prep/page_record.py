"""The page record: what the platform keeps about one textbook page.

One field group per row of the table «بيانات صفحة الكتاب» in ``docs/plan/02-Page-Understanding.md``, plus D102 (mixed
Arabic, English and symbols). The page's own words are kept as printed; explanation and translation live elsewhere.

Positions: every box is ``[x0, y0, x1, y1]`` as a share of the page, 0 to 1, origin at the TOP-LEFT corner, x to the
right and y down, whatever the reading direction.

Text: ``text`` holds the element as printed, in reading order, with maths between ``$`` signs as LaTeX. ``segments`` is
the same content cut into runs with language, direction, function and order (D102).

What is drawn over or through the print is written in the LaTeX, with commands that KaTeX renders:

- terms struck out when they cancel: ``\\cancel{x+3}``, on every struck term;
- a vector in bold: ``\\boldsymbol{a}`` (slanted) or ``\\mathbf{v}`` (upright);
- a half-arrow (a vector): ``\\overrightharpoon{AB}``, or ``\\overset{\\rightharpoonup}{\\mathbf{v}}`` over one letter. It is
  not the full arrow ``\\overrightarrow{AB}``, which these books keep for a ray.

An answer that the book prints as a WRONG one (crossed out, or under the word «خطأ») is recorded as printed, with
``shown_as_wrong`` set on it and on every part of it. Nothing may teach it, quote it as a rule or use it as a solution.
"""

import re
from enum import StrEnum
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, SerializerFunctionWrapHandler, model_serializer, model_validator

SCHEMA_VERSION = "1"

Unit = Annotated[float, Field(ge=0, le=1)]
BBox = tuple[Unit, Unit, Unit, Unit]
SAME_PLACE = 0.001
"""Of a page: what rounding moves an edge by."""
ElementId = Annotated[str, Field(pattern=r"^[A-Za-z0-9_\-]+/p\d{3}/[a-z][a-z0-9.]*$")]


class RecordModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


# --- D102: language, direction, function and order of each run ----------------------------------------------------


class Language(StrEnum):
    ARABIC = "ar"
    ENGLISH = "en"
    SYMBOLS = "symbols"


class Direction(StrEnum):
    RTL = "rtl"
    LTR = "ltr"


class SegmentFunction(StrEnum):
    TEXT = "text"
    MATH = "math"
    NUMBER = "number"


class ContentSegment(RecordModel):
    order: int = Field(ge=0)
    content: str = Field(min_length=1, description="As printed. LaTeX without dollar signs when function is math.")
    language: Language
    direction: Direction
    function: SegmentFunction


# --- row «الموقع»: position and reading order, shared by every element --------------------------------------------


class PositionSource(StrEnum):
    TEXT_LAYER = "text_layer"
    DRAWING = "drawing"
    TEXT_LAYER_AND_DRAWING = "text_layer_and_drawing"
    PARTS = "parts"
    """Union of the element's own parts; it has no printed area of its own."""
    ESTIMATED = "estimated"
    """At least one side of the box was judged by eye."""


class ElementBase(RecordModel):
    id: ElementId
    parent_id: ElementId | None = None
    reading_order: int = Field(ge=0)
    bbox: BBox
    line_boxes: list[BBox] = Field(
        default=[],
        description="One box for each printed line, from the top, when the element runs over several and is shown from the "
        "picture. ``bbox`` is around them all. Left out of the file when empty.",
    )
    position_source: PositionSource
    anchor_words: list[int] = Field(default=[], description="Indices of the text-layer words of the element itself.")
    anchor_drawings: list[int] = Field(default=[], description="Indices of the drawing regions of the element itself.")
    anchor_images: list[int] = Field(default=[], description="Indices of the embedded images of the element itself.")
    text: str = ""
    segments: list[ContentSegment] = []
    text_layer: str | None = Field(None, description="The original text-layer string of the anchored lines, unedited.")
    unresolved: str | None = Field(None, description="What the reader could not settle (D37); nothing may rely on it.")
    shown_as_wrong: bool = Field(
        False, description="The book prints this as a wrong answer, crossed out or headed so. Left out of the file when false."
    )

    @model_validator(mode="after")
    def _box_has_area(self) -> "ElementBase":
        x0, y0, x1, y1 = self.bbox
        if x0 >= x1 or y0 >= y1:
            raise ValueError(f"{self.id}: empty or inverted box")
        return self

    @model_validator(mode="after")
    def _lines_make_the_box(self) -> "ElementBase":
        if not self.line_boxes:
            return self
        if len(self.line_boxes) == 1 or any(x0 >= x1 or y0 >= y1 for x0, y0, x1, y1 in self.line_boxes):
            raise ValueError(f"{self.id}: one line alone, or an empty or inverted one")
        if [box[1] for box in self.line_boxes] != sorted(box[1] for box in self.line_boxes):
            raise ValueError(f"{self.id}: its lines are not from the top")
        left, top, right, bottom = zip(*self.line_boxes, strict=True)
        around = (min(left), min(top), max(right), max(bottom))
        if any(abs(one - other) > SAME_PLACE for one, other in zip(around, self.bbox, strict=True)):
            raise ValueError(f"{self.id}: its box is not the one around its lines")
        return self

    @model_serializer(mode="wrap")
    def _leave_out_the_usual_case(self, handler: SerializerFunctionWrapHandler) -> dict[str, Any]:
        """A loaded page is recognised by the hash of its record, so a new field must not change the old records."""
        data: dict[str, Any] = handler(self)
        if not data.get("shown_as_wrong"):
            data.pop("shown_as_wrong", None)
        if not data.get("line_boxes"):
            data.pop("line_boxes", None)
        return data


# --- one class per row of the table -------------------------------------------------------------------------------


class Heading(ElementBase):
    """عنوان وعنوان فرعي"""

    type: Literal["heading"] = "heading"
    level: int = Field(ge=1, le=6)
    governs: list[ElementId] = Field(default=[], description="Elements on this page that belong under the heading.")


class Paragraph(ElementBase):
    """الفقرات"""

    type: Literal["paragraph"] = "paragraph"
    role: Literal["body", "side_note", "caption", "running_header"] = "body"
    printed_label: str | None = Field(None, description="Title printed on a note, such as «أتذكَّر».")


class DefinitionLaw(ElementBase):
    """التعريفات والقوانين"""

    type: Literal["definition_law"] = "definition_law"
    printed_label: str = Field(description="Word on the box, such as «نظرية».")
    name: str | None = None
    conditions: list[str] = []
    domain: list[str] = []
    symbols: list[str] = []
    exceptions: list[str] = []


class Equation(ElementBase):
    """المعادلات"""

    type: Literal["equation"] = "equation"
    latex: str = Field(min_length=1)
    source_lines: list[int] = Field(default=[], description="Indices of the text-layer lines the equation stands on.")


class TableCell(RecordModel):
    row: int = Field(ge=0)
    column: int = Field(ge=0, description="Counted from the reading start: the right edge for an Arabic table.")
    row_span: int = Field(1, ge=1)
    column_span: int = Field(1, ge=1)
    header: Literal["column", "row"] | None = None
    text: str
    bbox: BBox | None = None


class Table(ElementBase):
    """الجداول"""

    type: Literal["table"] = "table"
    direction: Direction
    cells: list[TableCell] = Field(min_length=1)
    units: list[str] = []
    footnotes: list[str] = []

    @model_validator(mode="after")
    def _cells_do_not_collide(self) -> "Table":
        taken: set[tuple[int, int]] = set()
        for cell in self.cells:
            for row in range(cell.row, cell.row + cell.row_span):
                for column in range(cell.column, cell.column + cell.column_span):
                    if (row, column) in taken:
                        raise ValueError(f"{self.id}: two cells at row {row}, column {column}")
                    taken.add((row, column))
        return self


class Figure(ElementBase):
    """الرسوم وعناصرها"""

    type: Literal["figure"] = "figure"
    figure_kind: str = Field(description="graph, geometric_drawing, photo, map, diagram, icon ...")
    title: str | None = None
    legend: str | None = None
    axes: list[str] = []
    scale: str | None = None
    visible_relations: list[str] = Field(default=[], description="What the drawing itself shows, not what it implies.")


class FigurePart(ElementBase):
    """One tappable part of a figure: a label, point, line, curve, axis or region (D17, «شو هاي؟»)."""

    type: Literal["figure_part"] = "figure_part"
    part_kind: Literal["label", "point", "line", "curve", "axis", "region", "object"]


class Example(ElementBase):
    """الأمثلة المحلولة. ``text`` is the statement."""

    type: Literal["example"] = "example"
    printed_label: str | None = None
    givens: list[str] = []
    required: list[str] = []
    result: str | None = None


class SolutionStep(ElementBase):
    """A printed step of a solution, with the reason printed beside it."""

    type: Literal["solution_step"] = "solution_step"
    step_number: int = Field(ge=1)
    method: int = Field(1, ge=1, description="Printed order of the solution method (D27).")
    reason: str | None = None
    reason_segments: list[ContentSegment] = []
    reason_bbox: BBox | None = None


class Practice(ElementBase):
    """التدريب. ``text`` is the instructions; shared content sits in ``shared_content``."""

    type: Literal["practice"] = "practice"
    printed_label: str | None = None
    shared_content: list[ElementId] = []


class Question(ElementBase):
    """السؤال وفروعه"""

    type: Literal["question"] = "question"
    number: str | None = Field(None, description="As printed, such as «12» or «a».")
    result: str | None = Field(None, description="Final answer, only where the page prints a solution.")


class Option(ElementBase):
    """خيار من خيارات السؤال"""

    type: Literal["option"] = "option"
    label: str


Element = Annotated[
    Heading
    | Paragraph
    | DefinitionLaw
    | Equation
    | Table
    | Figure
    | FigurePart
    | Example
    | SolutionStep
    | Practice
    | Question
    | Option,
    Field(discriminator="type"),
]


# --- rows «الصفحة», «وحدة ودرس», «العلاقات» -----------------------------------------------------------------------


class RelationType(StrEnum):
    CONTINUES_ON_NEXT_PAGE = "continues_on_next_page"
    USES_FIGURE = "uses_figure"
    USES_TABLE = "uses_table"
    SOLUTION_STEP_OF = "solution_step_of"
    SUB_QUESTION_OF = "sub_question_of"
    OPTION_OF = "option_of"
    PART_OF_FIGURE = "part_of_figure"
    REFERS_TO = "refers_to"


class Relation(RecordModel):
    type: RelationType
    source: ElementId
    target: ElementId


class SourcePage(RecordModel):
    source_name: str
    file_version: str = Field(description="SHA-256 of the PDF file.")
    pdf_page_index: int = Field(ge=1, description="Order of the sheet in the PDF, starting at 1.")
    printed_page_number: str | None = Field(description="As printed; None when the page prints none.")
    orientation: Literal["portrait", "landscape"]


class BookSection(RecordModel):
    kind: Literal["unit", "lesson"]
    number: str | None
    name: str | None
    parent: str | None = Field(None, description="Number or name of the unit a lesson belongs to.")
    starts_on_page: int | None = Field(None, description="PDF sheet; None when it was not established.")
    ends_on_page: int | None = None


class PageRecord(RecordModel):
    schema_version: Literal["1"] = "1"
    coordinates: Literal["page_relative_top_left"] = "page_relative_top_left"
    reader: str
    page: SourcePage
    sections: list[BookSection] = []
    elements: list[Element]
    relations: list[Relation] = []

    @model_validator(mode="after")
    def _references_hold(self) -> "PageRecord":
        prefix = f"{self.page.source_name}/p{self.page.pdf_page_index:03d}/"
        by_id = {e.id: e for e in self.elements}
        if len(by_id) != len(self.elements):
            raise ValueError("duplicate element id")
        if any(not e.id.startswith(prefix) for e in self.elements):
            raise ValueError(f"every element id must start with {prefix}")
        if sorted(e.reading_order for e in self.elements) != list(range(len(self.elements))):
            raise ValueError("reading_order must be 0..n-1 without gaps")
        for element in self.elements:
            if element.parent_id is not None and element.parent_id not in by_id:
                raise ValueError(f"{element.id}: unknown parent {element.parent_id}")
        for relation in self.relations:
            if relation.source not in by_id:
                raise ValueError(f"relation from unknown element {relation.source}")
            crosses = relation.type in (RelationType.CONTINUES_ON_NEXT_PAGE, RelationType.REFERS_TO) or (
                not relation.target.startswith(prefix)
            )
            if not crosses and relation.target not in by_id:
                raise ValueError(f"relation to unknown element {relation.target}")
        figures = {r.source for r in self.relations if r.type is RelationType.PART_OF_FIGURE}
        for element in self.elements:
            if element.type == "figure_part" and element.id not in figures:
                raise ValueError(f"{element.id}: figure part without a figure")
        return self


_MATH = re.compile(r"\$([^$]+)\$")
_LATIN = re.compile(r"[A-Za-z][A-Za-z0-9 ,.'’\-]*[A-Za-z0-9]|[A-Za-z]")
_ARABIC = re.compile(r"[\u0600-\u06ff]")


def split_segments(text: str) -> list[ContentSegment]:
    """Cut a text with ``$maths$`` into runs of one language, in reading order."""
    segments: list[ContentSegment] = []

    def add(content: str, language: Language, function: SegmentFunction) -> None:
        content = content.strip()
        if content:
            direction = Direction.RTL if language is Language.ARABIC else Direction.LTR
            segments.append(
                ContentSegment(order=len(segments), content=content, language=language, direction=direction, function=function)
            )

    def add_plain(part: str) -> None:
        if not _ARABIC.search(part) and not _LATIN.search(part):
            if re.fullmatch(r"\s*[\d.,/:\-–\s]+\s*", part) and re.search(r"\d", part):
                add(part, Language.SYMBOLS, SegmentFunction.NUMBER)
            elif part.strip() and segments and segments[-1].function is not SegmentFunction.MATH:
                segments[-1].content += part.rstrip()
            else:
                add(part, Language.SYMBOLS, SegmentFunction.TEXT)
            return
        cursor = 0
        for match in _LATIN.finditer(part):
            if part[cursor : match.start()].strip():
                add(part[cursor : match.start()], Language.ARABIC, SegmentFunction.TEXT)
            add(match.group(), Language.ENGLISH, SegmentFunction.TEXT)
            cursor = match.end()
        if part[cursor:].strip():
            add(part[cursor:], Language.ARABIC, SegmentFunction.TEXT)

    cursor = 0
    for match in _MATH.finditer(text):
        add_plain(text[cursor : match.start()])
        add(match.group(1), Language.SYMBOLS, SegmentFunction.MATH)
        cursor = match.end()
    add_plain(text[cursor:])
    return segments


def page_record_json_schema() -> dict[str, object]:
    return PageRecord.model_json_schema()


def is_derivation(element: dict[str, Any]) -> bool:
    """Whether an example is only a rule being worked out in the lesson, which the readers of a book name ``demo``."""
    return element["type"] == "example" and str(element["id"]).rpartition("/")[2].startswith("demo")
