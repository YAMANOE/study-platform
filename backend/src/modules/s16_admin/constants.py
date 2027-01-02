"""Constants of the administration."""

from enum import StrEnum

ACTION_MAX_LENGTH = 60
ACTOR_MAX_LENGTH = 40
DETAIL_MAX_LENGTH = 60
DEVICE_MAX_LENGTH = 60
REASON_MAX_LENGTH = 500


class ActorKind(StrEnum):
    STAFF = "staff"
    AGENT = "agent"
    """One of the agents of Agent-Roles-AR.md, once they run: its key stands where an account's id does."""


class TargetKind(StrEnum):
    STUDENT = "student"
    ACCOUNT = "account"
    ROLE = "role"
    QUESTION = "question"
    RECOVERY_REQUEST = "recovery_request"
    CODE_BATCH = "code_batch"


class Outcome(StrEnum):
    DONE = "done"
    REFUSED = "refused"
    """Asked for without the permission."""
