"""What the plan takes and answers. ``docs/api-planner.md`` is the contract."""

import uuid
from datetime import date, datetime
from itertools import pairwise
from typing import Annotated, Literal, Self

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, model_validator

from ...common.pagination import MAX_INTEGER_ID
from ...common.schemas import EncodableText
from ...s05_library.constants import ACTIVITY_ID_MAX_LENGTH, BOOK_ID_MAX_LENGTH
from ..schemas import LessonPlace
from .constants import DAY_MINUTES, LABEL_MAX_LENGTH, LONGEST, QUARTER, SHORTEST, STEP, DoneBy, Origin, Reason, State

BookId = Annotated[str, Field(min_length=1, max_length=BOOK_ID_MAX_LENGTH)]
Page = Annotated[int, Field(ge=1, le=MAX_INTEGER_ID)]
Minute = Annotated[int, Field(ge=0, le=DAY_MINUTES, multiple_of=STEP, description="Minutes since midnight in Jordan")]
Length = Annotated[int, Field(ge=SHORTEST, le=LONGEST, multiple_of=STEP)]
Weekday = Annotated[int, Field(ge=0, le=6, description="0 is Sunday, where the week begins")]
Version = Annotated[int, Field(ge=1, le=MAX_INTEGER_ID)]
Subject = Annotated[str, Field(min_length=1, max_length=200, description="The title of its books")]


def _said(text: str) -> str:
    if not text.strip():
        raise ValueError("is blank")
    return text.strip()


Label = Annotated[str, Field(max_length=LABEL_MAX_LENGTH), AfterValidator(_said)]


class Strict(EncodableText):
    model_config = ConfigDict(extra="forbid")


# --- tasks --------------------------------------------------------------------------------------------------------


class Place(Strict):
    """Where the task opens: an example or a question, or a page, or a whole lesson. The narrowest one named counts."""

    book_id: BookId
    first_page: Page | None = None
    """The first page of a lesson."""
    page: Page | None = None
    activity_id: Annotated[str, Field(min_length=1, max_length=ACTIVITY_ID_MAX_LENGTH)] | None = None

    @model_validator(mode="after")
    def _somewhere(self) -> Self:
        if self.first_page is None and self.page is None and self.activity_id is None:
            raise ValueError("names no lesson, page or activity")
        return self


class When(Strict):
    day: date | None = None
    start_minute: Minute | None = None

    @model_validator(mode="after")
    def _an_hour_has_a_day(self) -> Self:
        if self.start_minute is not None and self.day is None:
            raise ValueError("an hour needs a day")
        return self


class TaskAdd(When):
    place: Place
    minutes: Length = 45


class TaskChange(Strict):
    """Only what is named changes. ``when`` moves the task, also to no time."""

    version: Version
    place: Place | None = None
    when: When | None = None
    minutes: Length | None = None
    pinned: bool | None = None


class TaskVersion(Strict):
    version: Version


class TaskMark(TaskVersion):
    done: bool


class Stood(BaseModel):
    day: date
    start_minute: int | None


class TaskRead(BaseModel):
    id: uuid.UUID
    version: int
    subject: str
    book_id: str
    book_kind: Literal["student_book", "workbook"]
    lesson: LessonPlace | None
    page: int
    printed_page_number: str | None
    last_page: int
    activity_id: str | None
    day: date | None
    start_minute: int | None
    minutes: int
    pinned: bool
    origin: Origin
    reason: Reason | None
    state: State
    done_by: DoneBy | None
    moved_from: Stood | None
    can_undo: bool


class TaskRemoved(BaseModel):
    id: uuid.UUID
    version: int


# --- the student's time -------------------------------------------------------------------------------------------


class Hours(Strict):
    start_minute: Minute
    end_minute: Minute

    @model_validator(mode="after")
    def _forwards(self) -> Self:
        if self.end_minute <= self.start_minute:
            raise ValueError("ends before it starts")
        return self


class FreeTime(Hours):
    weekday: Weekday


class ProtectedTime(Hours):
    """School, a private lesson, sport, rest: nothing is planned over it, however near an exam is (D143)."""

    label: Label
    subject: Subject | None = None
    weekday: Weekday | None = None
    day: date | None = None

    @model_validator(mode="after")
    def _once_or_weekly(self) -> Self:
        if (self.weekday is None) == (self.day is None):
            raise ValueError("is either on a day of the week or on one day")
        return self


class ExamDay(Strict):
    subject: Subject
    day: date


class SubjectChoice(Strict):
    subject: Subject
    included: bool = True
    book_id: BookId | None = None
    first_page: Page | None = None
    """The lesson to begin with (D121). None: the one the student stopped in, or the first."""

    @model_validator(mode="after")
    def _both(self) -> Self:
        if (self.book_id is None) != (self.first_page is None):
            raise ValueError("a lesson is named by its book and its first page")
        return self


Daily = Annotated[int, Field(ge=QUARTER, le=12 * 60, multiple_of=QUARTER)]


class PlanSettings(Strict):
    daily_limit_minutes: Daily = 120
    session_minutes: Annotated[int, Field(ge=QUARTER, le=120, multiple_of=QUARTER)] = 45
    free: Annotated[list[FreeTime], Field(max_length=28)] = []
    protected: Annotated[list[ProtectedTime], Field(max_length=40)] = []
    exams: Annotated[list[ExamDay], Field(max_length=30)] = []
    subjects: Annotated[list[SubjectChoice], Field(max_length=30)] = []

    @model_validator(mode="after")
    def _holds_together(self) -> Self:
        for day in range(7):
            hours = sorted((one.start_minute, one.end_minute) for one in self.free if one.weekday == day)
            if any(later[0] < earlier[1] for earlier, later in pairwise(hours)):
                raise ValueError("two free times of one day overlap")
        names = [one.subject for one in self.subjects]
        if len(set(names)) != len(names):
            raise ValueError("a subject is there twice")
        return self


class SettingsWrite(Strict):
    version: Annotated[int, Field(ge=0, le=MAX_INTEGER_ID, description="The one that was read. 0 when none is saved.")]
    settings: PlanSettings


class SettingsRead(BaseModel):
    version: int
    settings: PlanSettings


class LessonChoice(LessonPlace):
    behind: bool
    """The student is through with it, so the planner leaves it out."""


class SubjectToPlan(BaseModel):
    subject: str
    lessons: list[LessonChoice]
    begins_at: int | None
    """The place in ``lessons`` the planner begins at when the student names none."""


class Setup(SettingsRead):
    today: date
    subjects: list[SubjectToPlan]


# --- the week -----------------------------------------------------------------------------------------------------


class ProtectedOn(BaseModel):
    """A protected time on one day of the answer."""

    day: date
    start_minute: int
    end_minute: int
    label: str
    subject: str | None


class PlanRead(BaseModel):
    today: date
    minute: int
    """Now, in Jordan."""
    tasks: list[TaskRead]
    """On the days that were asked for, in order."""
    waiting: list[TaskRead]
    """Without a day, or missed before these days: what has no time yet stays in sight (D143, D233)."""
    protected: list[ProtectedOn]
    exams: list[ExamDay]
    daily_limit_minutes: int | None
    """None while the student has not said."""
    empty: bool
    """No task was ever made."""
    last_plan: uuid.UUID | None
    """The plan of the planner that can still be taken back."""


# --- the planner --------------------------------------------------------------------------------------------------


class SessionPlanned(BaseModel):
    day: date
    start_minute: int
    minutes: int
    subject: str
    book_id: str
    book_kind: Literal["student_book", "workbook"]
    lesson: LessonPlace
    page: int
    last_page: int
    printed_page_number: str | None
    reason: Reason


class SubjectOutlook(BaseModel):
    subject: str
    lessons_finished: int
    """By the last day of the plan."""
    lessons_after: int
    """What does not fit into these days. Nothing calls it done (D143)."""
    finished_on: date | None
    """When the last lesson would end at this pace. None: not within a year."""
    exam_on: date | None
    lessons_after_exam: int
    """Would not be finished before the exam."""


class PlanPreview(BaseModel):
    """It changes nothing (D144)."""

    fingerprint: str
    """Goes back with «اعتمد»: what is applied is what was seen."""
    first_day: date
    last_day: date
    sessions: list[SessionPlanned]
    subjects: list[SubjectOutlook]
    replaced: int
    """Open tasks of the plan before, which this one takes the place of."""
    kept: int
    """Open tasks that stay: the student's own, the pinned, the ones begun today."""


class PlanApply(SettingsWrite):
    fingerprint: Annotated[str, Field(min_length=64, max_length=64)]


class PlanApplied(BaseModel):
    id: uuid.UUID
    applied_at: datetime
    first_day: date
    last_day: date
    added: int
    replaced: int
    settings_version: int


class PlanUndone(BaseModel):
    id: uuid.UUID
    removed: int
    brought_back: int
