"""Constants for the library."""

BOOK_ID_MAX_LENGTH = 40
BOOK_ID_PATTERN = r"^[A-Za-z0-9_\-]+$"
"""What the page record schema allows before the first ``/`` of an element id."""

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
