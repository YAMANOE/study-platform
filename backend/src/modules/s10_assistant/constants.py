"""Constants for the assistant."""

from datetime import timedelta
from enum import StrEnum

MESSAGE_MAX_LENGTH = 2_000
BODY_MAX_BYTES = 32 * 1024
SELECTION_MAX_LENGTH = 500
SUBJECT_MAX_LENGTH = 200

CONVERSATION_STARTED = "ConversationStarted"
CONVERSATION_DELETED = "ConversationDeleted"
MESSAGE_ASKED = "AssistantAsked"
MESSAGE_ANSWERED = "AssistantAnswered"
MEMORY_CHANGED = "AssistantMemoryChanged"
CONTENT_FAULT_FOUND = "ContentFaultFound"
"""For S13, when it exists: the reference of a question is missing or conflicts (D38, D137). It is no ticket."""

REPLY_FEATURE = "video.follow_up_question"
"""«سؤال متابعة كتابي مفتوح وشرح بديل مخصص للسياق»: the one feature that is an open written question, from Plus."""
MEMORY_FEATURE = "assistant.memory"
EXPLAIN_BACK_FEATURE = "assistant.explain_back"
REQUEST_FEATURE = "assistant.study_request"
FIND_FEATURE = "book.search"

LEASE = timedelta(minutes=2)
"""An answer still being written after this belongs to a program that died, and may be asked for again."""

HISTORY_TURNS = 6
HISTORY_TURN_LENGTH = 800
MAX_SOURCES = 8
MAX_FROM_GUIDES = 2
"""Of those, the most that may come from a teacher's guide: the student's own book comes first."""
MAX_OUTPUT_TOKENS = 900
MAX_ANSWER_LENGTH = 2_400
"""Characters. A longer answer stops at the sentence before."""
RELEVANT = 0.28
"""The least part of a question's weight the book must hold for the book to be asked at all."""
RELEVANT_WORDS = 3
"""Or this many of its words in one passage, for a long message about one thing."""
FOLLOW_UP_WORDS = 3
"""«طيب وبعدين؟» goes on from the answer before. A longer message that the books know nothing of is another question,
and no model is paid to say so."""
SAME_QUESTION = 0.72
"""From here on the student's words are a question of the book, copied."""


class Mode(StrEnum):
    ASK = "ask"
    EXPLAIN_BACK = "explain_back"
    """«خلّيني أشرحلك» (D138)."""


class Kind(StrEnum):
    """What an answer is. Only ``answer`` came from a model."""

    ANSWER = "answer"
    LADDER = "ladder"
    SOLUTION = "solution"
    MISSING = "missing"
    CONFLICT = "conflict"
    UNSETTLED = "unsettled"
    SCRIPTURE = "scripture"
    PRIVATE = "private"
    """Another student's account or the staff's side was asked for."""
    SAFETY = "safety"
    MEMORY = "memory"
    CHOOSE = "choose"
    REQUEST = "request"


class State(StrEnum):
    PENDING = "pending"
    DONE = "done"
    STOPPED = "stopped"
    FAILED = "failed"
