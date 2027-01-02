"""What the summaries answer. ``docs/api-student-summary.md`` is the contract."""

import uuid
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel

from ..planner.schemas import TaskRead
from ..schemas import ExamOnRecord, LessonPlace, Tally


class Paged(BaseModel):
    total: int
    page: int
    items_per_page: int
    has_more: bool


# --- answers ------------------------------------------------------------------------------------------------------


class AnswerCount(BaseModel):
    """Questions of the platform's bank by their first answer (D241), and those of exams handed in.

    Each is right or wrong, never both. Those of a book are not corrected by anyone, so they are in no count.
    """

    right: int = 0
    alone: int = 0
    """Of the right ones: with no hint and no solution opened before."""
    with_help: int = 0
    """The other right ones."""
    wrong: int = 0
    solution_opened: int = 0
    """Of the wrong ones: the student had the solution shown afterwards. In practice alone, as ``solved_later``."""
    solved_later: int = 0
    """Of the wrong ones: another try at it was right."""
    right_in_exams: int = 0
    """Of ``right``, and all of them in ``alone``: no help opens in an exam."""
    wrong_in_exams: int = 0


class AnswersOfDays(AnswerCount):
    first: date
    last: date
    """The same as ``first`` for a single day."""


class AnswerPeriod(AnswersOfDays):
    points: list[AnswersOfDays]
    """The oldest first. The last one ends today."""
    previous: AnswerCount | None
    """The same number of days just before. Null when the student had not begun to practise by then."""
    change: int | None
    """``right`` less the ``right`` before. Null with ``previous``."""


class PracticeOnHome(BaseModel):
    days: AnswerPeriod
    """The last seven, today among them."""
    weeks: AnswerPeriod
    """The last eight stretches of seven days. The last one is ``days``."""


class SubjectAnswers(AnswerCount):
    subject: str | None
    """Null for a book that left the library."""


class LessonAnswerCount(SubjectAnswers):
    book_id: str | None
    first_page: int | None
    """Null, with the book, for questions of an exam that names no lesson for them."""
    lesson: LessonPlace | None
    """Null for those, and when the library no longer knows a lesson that starts on this page."""


class WrongLesson(LessonAnswerCount):
    can_practise: bool
    """The bank has a question of the lesson to give this student now."""


class DayAnswers(LessonAnswerCount):
    day: date


class PracticeDetail(Paged):
    first: date
    last: date
    began_on: date | None
    """The day of the student's first answer ever. Null: there is none, and nothing below is a measurement."""
    count: AnswerCount
    days: list[AnswersOfDays]
    """Every day asked for, the oldest first. Empty while there is no answer at all."""
    subjects: list[SubjectAnswers]
    """Of these days, whatever subject is asked for: what there is to choose from."""
    most_wrong: list[WrongLesson]
    """The five lessons with the most wrong answers, the most first. A count, and no judgement of mastery (D140)."""
    rows: list[DayAnswers]
    """One for each lesson on each day, the last day first. This is what is paged."""


# --- tasks --------------------------------------------------------------------------------------------------------


class TaskCount(BaseModel):
    planned: int
    """Tasks that stand on these days, done or not."""
    done: int
    planned_minutes: int
    done_minutes: int
    """The planned length of the tasks that are done. Nothing measures how long the student sat."""


class TaskDay(TaskCount):
    day: date


class TasksOfDays(TaskCount):
    first: date
    last: date
    days: list[TaskDay]


class TaskDayDetail(TaskDay):
    tasks: list[TaskRead]


class TaskDetail(TaskCount):
    today: date
    first: date
    last: date
    days: list[TaskDayDetail]
    """Empty when the student never had a task."""


# --- books --------------------------------------------------------------------------------------------------------


class BookPosition(BaseModel):
    page: int
    printed_page_number: str | None
    share: float
    """``page`` of ``page_count``, from 0 to 1. Where they stopped, and not how much they read."""
    saved_at: datetime


class BookOnHome(BaseModel):
    book_id: str
    subject: str
    kind: Literal["student_book", "workbook"]
    grade: int
    semester: int
    page_count: int
    place: BookPosition | None
    """Null when the student never opened it."""


class BookSummary(BookOnHome):
    cover_url: str | None
    questions: int
    """In its lessons, left unsolved by the book. Its solved examples are not counted."""
    written: int
    """Of those, with something on the student's sheet."""


class BookSummaryList(BaseModel):
    books: list[BookSummary]


class LessonProgress(LessonPlace):
    last_page: int
    printed_page_number: str | None
    """On the lesson's first page."""
    state: Literal["done", "in_progress", "not_started"]
    """Done: every example and question of it was written on, or its explanation seen to the end. Nothing else ends it."""
    questions: int
    written: int
    hints: int
    """Questions a hint was opened on. No proof of weakness (D100)."""
    solutions: int


class BookDetail(BookSummary):
    lessons: list[LessonProgress]


# --- exams --------------------------------------------------------------------------------------------------------


class QuestionOutcome(BaseModel):
    number: int
    """On the paper, from 1."""
    outcome: Literal["correct", "wrong", "blank"]


class ExamLesson(Tally):
    lesson: LessonPlace | None
    """Null for the questions whose lesson the exam does not name."""
    questions: list[QuestionOutcome]


class ExamWithLessons(ExamOnRecord):
    subject: str
    lessons: list[ExamLesson]


class ExamDetail(Paged):
    exams: list[ExamWithLessons]
    """The last one handed in first."""


class ExamOnHome(BaseModel):
    attempt_id: uuid.UUID
    title: str
    subject: str
    kind: Literal["lesson", "unit"]
    submitted_at: datetime
    score: int
    total_marks: int


# --- the home -----------------------------------------------------------------------------------------------------


class ActivityName(BaseModel):
    activity_id: str
    kind: Literal["example", "question"]
    label: str | None
    number: str | None


class Stopped(BookOnHome):
    place: BookPosition
    lesson: LessonPlace | None
    """Null for a page in no lesson."""
    activity: ActivityName | None
    """The example or question that was open. Null when only the page was."""
    view: Literal["question", "explanation", "sheet"] | None


class StudentHome(BaseModel):
    today: date
    """In Jordan."""
    stopped: Stopped | None
    """The last book read. Null: none was opened."""
    today_tasks: list[TaskRead]
    tasks: TasksOfDays | None
    """The seven days that end today. Null when the student never had a task."""
    practice: PracticeOnHome | None
    """Null when the student never answered a question, in practice or in an exam."""
    books: list[BookOnHome]
    """Those the student opened, the last one read first, then the others of their grade."""
    exams: list[ExamOnHome]
    """The last five handed in, the last one first."""
    more_exams: bool
