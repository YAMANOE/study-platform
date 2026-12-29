"""What practice accepts and answers. ``docs/api-practice.md`` is the contract."""

import uuid
from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

from ..common.schemas import EncodableText
from ..s05_library.constants import ACTIVITY_ID_MAX_LENGTH, ACTIVITY_ID_PATTERN
from .constants import (
    MAX_CLIENT_SEQUENCE,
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
