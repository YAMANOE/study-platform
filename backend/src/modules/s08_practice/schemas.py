"""What practice accepts and answers. ``docs/api-practice.md`` is the contract."""

import uuid
from datetime import datetime
from typing import Annotated, Literal, Self

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, model_validator

from ..common.schemas import EncodableText
from ..s05_library.constants import ACTIVITY_ID_MAX_LENGTH, ACTIVITY_ID_PATTERN, BOOK_ID_MAX_LENGTH, BOOK_ID_PATTERN
from ..s05_library.schemas import LessonActivity
from .constants import (
    MAX_CLIENT_SEQUENCE,
    MAX_OPENED_AT_ONCE,
    MAX_POSITION_MS,
    MAX_STEP_INDEX,
    MAX_VERSION,
    POINT_X_RANGE,
    POINT_Y_RANGE,
)

ActivityId = Annotated[str, Field(pattern=ACTIVITY_ID_PATTERN, max_length=ACTIVITY_ID_MAX_LENGTH)]


class Asked(EncodableText):
    model_config = ConfigDict(extra="forbid")


class ExplanationPoint(Asked):
    """A moment in one version of an explanation."""

    explanation_version: Annotated[int, Field(ge=1, le=MAX_VERSION)]
    position_ms: Annotated[int, Field(ge=0, le=MAX_POSITION_MS)]
    step_index: Annotated[int, Field(ge=0, le=MAX_STEP_INDEX)]
    """The step on the board, from 1. 0 before the first."""


class PositionWrite(ExplanationPoint):
    activity_id: ActivityId
    client_sequence: Annotated[int, Field(ge=1, le=MAX_CLIENT_SEQUENCE)]


class PositionRead(BaseModel):
    activity_id: str
    explanation_version: int
    position_ms: int
    step_index: int
    client_sequence: int
    saved_at: datetime


class Point(Asked):
    x: Annotated[float, Field(ge=POINT_X_RANGE[0], le=POINT_X_RANGE[1], allow_inf_nan=False)]
    y: Annotated[float, Field(ge=POINT_Y_RANGE[0], le=POINT_Y_RANGE[1], allow_inf_nan=False)]
    p: Annotated[float, Field(ge=0, le=1, allow_inf_nan=False)]


class Stroke(Asked):
    tool: Literal["pen", "eraser"]
    points: Annotated[list[Point], Field(min_length=1)]


class SheetContent(Asked):
    """The student's own work. The board's lines are not in it: the web draws them again from ``started_from`` (D104)."""

    started_from: ExplanationPoint | None = None
    strokes: list[Stroke]
    typed: list[str]


class SheetWrite(SheetContent):
    activity_id: ActivityId
    base_revision: Annotated[int, Field(ge=0, le=MAX_VERSION)]
    """The revision this work was built on. 0 for the first save."""


class SheetSaved(BaseModel):
    revision: int
    saved_at: datetime


class SheetRead(SheetContent):
    activity_id: str
    revision: int
    saved_at: datetime


class SheetClear(Asked):
    activity_id: ActivityId


class SheetRestore(Asked):
    archived_sheet_id: uuid.UUID


class SheetReplaced(BaseModel):
    """Another sheet took the place of the one that was there."""

    activity_id: str
    revision: int
    """What the next save is built on. 0 when nothing was ever saved."""
    archived_sheet_id: uuid.UUID | None
    """Where the work that was on the sheet is now. Null when there was none."""


class ArchivedSheetRead(BaseModel):
    """One archived sheet, without its work: a list of whole sheets could be many megabytes."""

    id: uuid.UUID
    saved_at: datetime
    archived_at: datetime
    restored_at: datetime | None


class ArchivedSheetList(BaseModel):
    activity_id: str
    archived_sheets: list[ArchivedSheetRead]


class RejectedCopyRead(SheetContent):
    id: uuid.UUID
    activity_id: str
    base_revision: int
    rejected_at: datetime


class PreparedHint(Asked):
    level: Literal[1, 2]
    text: Annotated[str, Field(min_length=1, pattern=r"\S")]

    @model_validator(mode="after")
    def _closes_its_formulas(self) -> Self:
        if self.text.count("$") % 2:
            raise ValueError("a formula is not closed")

        return self


def _first_then_second(hints: list[PreparedHint]) -> list[PreparedHint]:
    if [hint.level for hint in hints] != [1, 2]:
        raise ValueError("a question has two hints, level 1 then level 2 (D96)")

    return hints


PreparedHints = Annotated[list[PreparedHint], AfterValidator(_first_then_second)]
"""What the loader accepts for one question."""


class HintOpen(Asked):
    activity_id: ActivityId
    level: Literal[1, 2]
    """There is no third (D96)."""


class HintRead(BaseModel):
    level: int
    text: str
    opened_at: datetime


class HintList(BaseModel):
    activity_id: str
    prepared: int
    """How many hints the question has: 2, or 0 when none are prepared."""
    opened: list[HintRead]
    """Only the ones the student asked for. The others are not sent."""


class SolutionsOpened(Asked):
    activity_ids: Annotated[list[ActivityId], Field(min_length=1, max_length=MAX_OPENED_AT_ONCE)]


class SolutionsRecorded(BaseModel):
    recorded: int
    """How many of them were not opened before."""


BookId = Annotated[str, Field(pattern=BOOK_ID_PATTERN, max_length=BOOK_ID_MAX_LENGTH)]


class PlaceWrite(Asked):
    book_id: BookId
    page: Annotated[int, Field(ge=1, le=MAX_VERSION)]
    activity_id: ActivityId | None = None
    view: Literal["question", "explanation", "sheet"] | None = None

    @model_validator(mode="after")
    def _holds_together(self) -> Self:
        if (self.activity_id is None) != (self.view is None):
            raise ValueError("an activity and how it was open go together")
        if self.activity_id is not None and not self.activity_id.startswith(f"{self.book_id}/p{self.page:03d}/"):
            raise ValueError("the activity is not on this page")

        return self


class PlaceRead(BaseModel):
    book_id: str
    page: int
    printed_page_number: str | None
    lesson_name: str | None
    activity_id: str | None
    view: Literal["question", "explanation", "sheet"] | None
    saved_at: datetime


class PlaceList(BaseModel):
    places: list[PlaceRead]


class ActivityWork(LessonActivity):
    """What a student did on an activity, as far as it was recorded. Nothing here says whether it was right."""

    explanation: Literal["opened", "finished"] | None
    """``finished`` when the student reached the end of the explanation as it is now."""
    hints_opened: int
    solution_opened: bool
    sheet_written: bool
    """Whether there is work on the sheet, or on one put away."""


class LessonWork(BaseModel):
    book_id: str
    first_page: int
    activities: list[ActivityWork]
