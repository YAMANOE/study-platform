"""Constants for the library."""

BOOK_ID_MAX_LENGTH = 40
BOOK_ID_PATTERN = r"^[A-Za-z0-9_\-]+$"
"""What the page record schema allows before the first ``/`` of an element id."""

ACTIVITY_ID_MAX_LENGTH = 100
ACTIVITY_ID_PATTERN = r"^[A-Za-z0-9_\-]+/p\d{3}/[a-z][a-z0-9.]*$"
"""An activity is an ``example`` or a ``question`` element of a page record, and its id is the element's."""

TITLE_MAX_LENGTH = 200
CURRICULUM_VERSION_MAX_LENGTH = 40
PRINTED_NUMBER_MAX_LENGTH = 20
SHA256_LENGTH = 64
IMAGE_FILE_MAX_LENGTH = 100

UNREVIEWED = "unreviewed"
REVIEWED = "reviewed"

UNSETTLED = "unsettled"
"""Sent in ``unresolved`` in place of the reader's own note, which stays in the record."""

BOOK_PUBLISHED = "BookPublished"
PAGE_PUBLISHED = "PagePublished"
SOLUTION_PUBLISHED = "SolutionPublished"

# The board draft's made-up timing: nothing was spoken or measured. A step stays on the board for STEP_BASE_MS, plus
# STEP_MS_PER_SYMBOL for each symbol written (a LaTeX command counts as one), plus REASON_MS_PER_CHARACTER for the
# reason, never less than STEP_MIN_MS or more than STEP_MAX_MS.
STEP_BASE_MS = 3_000
STEP_MS_PER_SYMBOL = 150
REASON_MS_PER_CHARACTER = 40
STEP_MIN_MS = 4_000
STEP_MAX_MS = 20_000
BOARD_DRAFT_VERSION = 1
"""Raise it whenever the numbers above change: a saved position is a time in one version of the explanation."""
