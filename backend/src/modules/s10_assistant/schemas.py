"""What the assistant accepts and answers. ``docs/api-assistant.md`` is the contract."""

import uuid
from datetime import datetime
from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from ..common.pagination import MAX_INTEGER_ID
from ..common.schemas import EncodableText
from ..s05_library.constants import ACTIVITY_ID_MAX_LENGTH, ACTIVITY_ID_PATTERN, BOOK_ID_MAX_LENGTH, BOOK_ID_PATTERN
from ..s05_library.schemas import PageName
from .constants import MESSAGE_MAX_LENGTH, SELECTION_MAX_LENGTH, SUBJECT_MAX_LENGTH, Kind, Mode, State
from .passages import CitedKind


class Asked(EncodableText):
    model_config = ConfigDict(extra="forbid")


View = Literal["page", "question", "hints", "solution", "explanation", "sheet"]


ElementId = Annotated[str, Field(pattern=ACTIVITY_ID_PATTERN, max_length=ACTIVITY_ID_MAX_LENGTH)]


class OpenPlace(Asked):
    """Where the student is: what the answer is about."""

    book_id: Annotated[str, Field(pattern=BOOK_ID_PATTERN, max_length=BOOK_ID_MAX_LENGTH)]
    page: Annotated[int, Field(ge=1, le=MAX_INTEGER_ID)]
    """Order of the sheet in the PDF, as in the library."""
    activity_id: ElementId | None = None
    view: View | None = None

    @model_validator(mode="after")
    def _is_one_place(self) -> Self:
        for name in ("activity_id", "selected_element"):
            named = getattr(self, name, None)
            if named is not None and not named.startswith(f"{self.book_id}/p"):
                raise ValueError(f"{name} is of another book")

        return self


class Place(OpenPlace):
    selected_element: ElementId | None = None
    """The paragraph, formula or figure the student pointed at (D138)."""
    selected_text: Annotated[str, Field(min_length=1, max_length=SELECTION_MAX_LENGTH)] | None = None


class ConversationStart(Asked):
    mode: Mode = Mode.ASK
    place: OpenPlace | None = None


class Sees(Asked):
    """What of the student's place goes to the model with the question. What is off is not sent."""

    page: bool = True
    """Off, only the book is known, and nothing of ``question`` or ``writing`` either."""
    question: bool = True
    writing: bool = False
    """The lines typed on the question's sheet. Handwriting is not read, so it never goes. Off unless the student says
    so: what may go to a provider outside is not settled (D213)."""


class MessageSend(Asked):
    text: Annotated[str, Field(min_length=1, max_length=MESSAGE_MAX_LENGTH, pattern=r"\S")]
    place: Place | None = None
    """Left out when it is the conversation's."""
    sees: Sees = Sees()
    without_memory: bool = False
    """An explanation without the student's preferences, this once (D136)."""


class Picture(BaseModel):
    """What to cut out of the page's own picture."""

    region: tuple[float, float, float, float]
    """Left, top, right and bottom, in fractions of the page."""
    width: int
    height: int
    image_widths: list[int]


class Citation(BaseModel):
    """Opens the page: ``/book/{book_id}/{page}`` in the web app, with ``element_id`` to bring into view."""

    n: int
    """What ``[[n]]`` in the text names."""
    source: Literal["book", "teacher_guide", "platform"]
    """``platform`` is the platform's own solution, and is never called the book's or the guide's (D137)."""
    book_id: str
    book_title: str
    book_kind: Literal["student_book", "workbook", "teacher_guide"]
    page: int
    printed_page_number: str | None
    element_id: str
    """The smallest thing it rests on: the step, and not the whole example."""
    kind: CitedKind = "text"
    label: str | None = None
    """For a solution: what it is to be called."""
    picture: Picture | None = None
    """None for a teacher's guide: its page is named and not shown."""


class OpenHint(BaseModel):
    do: Literal["open_hint"] = "open_hint"
    activity_id: str
    level: Literal[1, 2]


class ShowSolution(BaseModel):
    do: Literal["show_solution"] = "show_solution"
    activity_id: str


class OpenPage(BaseModel):
    do: Literal["open_page"] = "open_page"
    book_id: str
    page: int
    printed_page_number: str | None
    element_id: str | None = None


class ChooseSubject(BaseModel):
    do: Literal["choose_subject"] = "choose_subject"
    label: str
    book_id: str | None
    """A book of the subject to send back in ``place``. Null for «مادة ثانية»."""


class ChooseBook(BaseModel):
    do: Literal["choose_book"] = "choose_book"
    label: str
    book_id: str
    page: int
    printed_page_number: str | None


class StartExam(BaseModel):
    """The student starts it, with «ابدأ الامتحان». The assistant never does (D139)."""

    do: Literal["start_exam"] = "start_exam"
    exam_id: str
    title: str
    scope: str
    duration_minutes: int
    question_count: int


Action = Annotated[OpenHint | ShowSolution | OpenPage | ChooseSubject | ChooseBook | StartExam, Field(discriminator="do")]


class Step(BaseModel):
    """One part of a request of several (D139)."""

    what: Literal["last_exam", "explain", "practice", "exam", "plan", "ticket"]
    state: Literal["done", "waits_for_student", "not_done"]
    message: str
    actions: list[Action] = []


class AnswerParts(BaseModel):
    """What an answer carries beside its words."""

    citations: list[Citation] = []
    actions: list[Action] = []
    steps: list[Step] = []
    basis: Literal["book", "platform", "mixed"] | None = None
    """What its citations are: pages, the platform's own solution (D98), or both."""
    cut: bool = False
    """It was longer than an answer may be, and ends at a whole sentence."""
    memory_used: list[str] = []
    """The preferences that shaped it, so the student can ask why (D136)."""


class MessageRead(AnswerParts):
    id: uuid.UUID
    author: Literal["student", "assistant"]
    kind: Kind | None
    state: State
    text: str
    place: Place | None
    created_at: datetime


class ConversationRead(BaseModel):
    id: uuid.UUID
    mode: Mode
    place: OpenPlace | None
    created_at: datetime
    last_message_at: datetime
    page_name: PageName | None = None
    """In the list: the printed number and the lesson of its page, which is how a student knows it."""


class ConversationDetail(ConversationRead):
    messages: list[MessageRead]


class ConversationList(BaseModel):
    conversations: list[ConversationRead]


class Allowance(BaseModel):
    available: bool
    """False when no model is set up or the owners stopped the assistant."""
    message: str | None
    replies_today: int
    replies_per_day: int
    near_limit: bool
    """From 80% of the day or of the month (D245)."""
    again_at: datetime


PreferenceKey = Literal["style", "detail", "dialect"]
VALUES: dict[str, tuple[str, ...]] = {
    "style": ("drawing", "real_example", "step_by_step", "story"),
    "detail": ("short", "normal", "long"),
    "dialect": ("jordanian", "standard"),
}
"""Closed lists, so nothing else a student says can be kept as a preference."""

EVERY_SUBJECT = "*"
Subject = Annotated[str, Field(min_length=1, max_length=SUBJECT_MAX_LENGTH)]


class PreferenceWrite(Asked):
    subject: Subject
    """The title of a subject in the library, or ``*`` for every subject, which only the student chooses (D136)."""
    key: PreferenceKey
    value: Annotated[str, Field(max_length=20)]
    lasting: bool = True

    @model_validator(mode="after")
    def _is_known(self) -> Self:
        if self.value not in VALUES[self.key]:
            raise ValueError(f"{self.key} is one of {', '.join(VALUES[self.key])}")

        return self


class PreferenceForget(Asked):
    subject: Subject | None = None
    key: PreferenceKey | None = None


class PreferenceRead(BaseModel):
    subject: str
    key: PreferenceKey
    value: str
    lasting: bool
    source: Literal["chat", "settings"]
    set_at: datetime
    until: datetime | None


class RememberedPlace(BaseModel):
    book_id: str
    page: int
    printed_page_number: str | None
    activity_id: str | None
    saved_at: datetime


class MemoryRead(BaseModel):
    preferences: list[PreferenceRead]
    places: list[RememberedPlace]
    """Where the student stopped in each book. S08's record, shown because the assistant uses it; forgotten there."""


class HeldQuestionRead(BaseModel):
    id: uuid.UUID
    activity_id: str
    book_id: str
    page: int
    printed_page_number: str | None
    reason: Literal["missing", "conflict", "unsettled"]
    held_at: datetime
    mended: bool
    """There is something new to go back to."""


class HeldQuestionList(BaseModel):
    questions: list[HeldQuestionRead]


class Found(BaseModel):
    book_id: str
    book_title: str
    book_kind: Literal["student_book", "workbook"]
    page: int
    printed_page_number: str | None
    element_id: str
    lesson_name: str | None
    kind: str


class FindResult(BaseModel):
    places: list[Found]
    question: str | None = None
    """Asked when the subject or the book is not known (D47, D48)."""
    options: list[ChooseSubject | ChooseBook] = []


class Ref(BaseModel):
    id: uuid.UUID


class Turn(BaseModel):
    """What an operation of asking is remembered by: ids alone, so deleting a conversation leaves no words behind."""

    question_id: uuid.UUID
    answer_id: uuid.UUID


class Done(BaseModel):
    changed: bool
