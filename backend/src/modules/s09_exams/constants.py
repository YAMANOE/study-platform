"""Constants for exams."""

from datetime import timedelta

EXAM_PUBLISHED = "ExamPublished"
ATTEMPT_STARTED = "AttemptStarted"
SAVE_ANSWER = "SaveAnswer"
"""D200's name. It says that a choice was saved, and never which."""
ATTEMPT_MOVED = "AttemptMoved"
ATTEMPT_SUBMITTED = "AttemptSubmitted"
EXAM_SCORED = "ExamScored"
"""D200's name. S11 asks for the result by the attempt's id."""
FAULT_RECORDED = "PlatformFaultRecorded"

OUTAGE_ALLOWANCE = timedelta(minutes=5)
"""For the whole attempt, however often the connection is lost (D130)."""

CONTACT_EVERY = timedelta(seconds=5)
"""How often an open paper says that it is there. No document gives a number."""

OUTAGE_FROM = 2 * CONTACT_EVERY
"""A longer silence than this is a lost connection. It then counts from the last contact, which is the last moment the
connection is known to have worked."""

HELP_CLOSED = "عندك امتحان جارٍ. صفحات الكتاب والتلميحات والشرح والحلول تفتح بعد تسليمه."
"""What the student reads in place of any help while an exam runs."""

EXAM_ID_MAX_LENGTH = 40
QUESTION_ID_MAX_LENGTH = 40
OPTION_ID_MAX_LENGTH = 8
MAX_SEQUENCE = 2**31 - 1
