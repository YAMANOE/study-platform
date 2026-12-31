"""Constants of the plan. Where no document gives a number, it is a first guess written down in ``docs/api-planner.md``."""

from datetime import timedelta
from enum import StrEnum
from zoneinfo import ZoneInfo

JORDAN = ZoneInfo("Asia/Amman")
"""Days and hours of a plan are the student's own wall clock, and never UTC."""

TASK_ADDED = "PlanTaskAdded"
TASK_CHANGED = "PlanTaskChanged"
TASK_REMOVED = "PlanTaskRemoved"
TASK_DONE = "PlanTaskDone"
SETTINGS_SAVED = "PlanSettingsSaved"
PLAN_APPLIED = "PlanApplied"
PLAN_UNDONE = "PlanUndone"

DAY_MINUTES = 24 * 60
STEP = 5
"""Hours and lengths are whole fives of minutes. The screens move by a quarter."""
SHORTEST, LONGEST = 5, 240
MAX_OPEN_TASKS = 400
MAX_DAYS_READ = 62
FURTHEST = timedelta(days=366)
LABEL_MAX_LENGTH = 60

QUARTER = 15
BREAK_MINUTES = 15
"""Between two sessions of the planner (D145 protects rest, and gives no length)."""
MINUTES_OF_A_PAGE = {"student_book": 10, "workbook": 15}
EXAM_IS_NEAR = 7
"""Days before an exam in which its subject goes first."""
SESSIONS_OF_A_NEAR_EXAM = 2
"""A day, while another subject still waits: the day's own lessons are not pushed out."""
LOOK_AHEAD = 366


class Origin(StrEnum):
    STUDENT = "student"
    PLANNER = "planner"


class State(StrEnum):
    """Worked out from what is stored and the clock, so no job has to run for a task to be missed on time."""

    PLANNED = "planned"
    STARTED = "started"
    DONE = "done"
    MISSED = "missed"


class DoneBy(StrEnum):
    STUDENT = "student"
    """The student ticked it. It proves nothing about mastery (D144, D241)."""
    EVIDENCE = "evidence"
    """An exam of the lesson was handed in."""


class Reason(StrEnum):
    NEXT_IN_BOOK = "next_in_book"
    EXAM_NEAR = "exam_near"
