"""Constants for the active study device."""

from datetime import timedelta
from enum import StrEnum

STUDY_STARTED = "StudyStarted"
STUDY_MOVED = "StudyMoved"
UNUSUAL_SWITCHING = "UnusualSwitchingDetected"
"""For whoever reviews accounts (S16, S13). Switching alone proves nothing and blocks nobody (D160, D161)."""

UNUSUAL_MOVES = 6
UNUSUAL_WINDOW = timedelta(hours=24)
"""This many moves in this time, and the next one asks for the password. D160 gives no number."""


class StudyUse(StrEnum):
    """What a request does, which decides whether it has to come from the active device."""

    READ = "read"
    """Opens study content: a page, an explanation, an exam paper."""
    WRITE = "write"
    """Changes the student's work. It cannot be stored after study moved, however late it arrives (D228)."""
    PAPER_PHOTO = "paper_photo"
    """Sends a photo of a solution on paper from the phone while the laptop studies (D110). It is no second study, and
    opens nothing else. No route uses it yet: there is no photo feature."""
