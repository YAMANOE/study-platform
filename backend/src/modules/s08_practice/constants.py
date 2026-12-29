"""Constants for practice and MathLab."""

SHEET_CREATED = "SheetCreated"
SHEET_CLEARED = "SheetCleared"
"""The sheet became a clean one. The work that was on it is archived."""
SHEET_RESTORED = "SheetRestored"
HINTS_PUBLISHED = "HintsPublished"
HELP_OPENED = "HelpOpened"
"""A hint or a solution, the first time the student opened it. Evidence for S11, and no proof of weakness (D100)."""

MAX_OPENED_AT_ONCE = 100
"""«إظهار حلول كل الفروع» opens the solutions of a whole group of questions."""

# First guesses, measured on nobody's handwriting yet. They bound what one student can store under one question.
SHEET_MAX_BYTES = 2 * 1024 * 1024
SHEET_MAX_STROKES = 2_000
SHEET_MAX_POINTS = 30_000
"""Over all strokes. At four decimals this many points is about 1.2 MB."""
SHEET_MAX_LINES = 200
SHEET_MAX_LINE_LENGTH = 1_000

# Shares of the sheet's width. The room around 0 to 1 is for a pen that strays off the edge, and for a long sheet:
# refusing one point would refuse the whole save.
POINT_X_RANGE = (-1.0, 2.0)
POINT_Y_RANGE = (-1.0, 100.0)

MAX_POSITION_MS = 24 * 60 * 60 * 1000
MAX_STEP_INDEX = 10_000
MAX_VERSION = 2**31 - 1
MAX_CLIENT_SEQUENCE = 2**53 - 1
"""The largest whole number JavaScript keeps exact."""
