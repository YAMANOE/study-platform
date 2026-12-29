import uuid
from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

from ...common.schemas import EncodableText


class ActiveDevice(BaseModel):
    id: uuid.UUID
    name: str
    last_activity_at: datetime
    since: datetime
    """When study came to it."""


class StudyRead(BaseModel):
    active_device: ActiveDevice | None
    """Null when no device studies: before the first time, and after the active one is removed."""
    here: bool
    """Whether it is the device making the request."""
    registered: bool
    """Whether the device making the request is one of the student's registered ones."""
    version: int
    """Send it back when moving study."""
    password_needed: bool
    """Whether moving study now asks for the password."""
    password_reason: Literal["running_exam", "unusual_moves"] | None
    """Why it does: an exam is under way (D160), or study moved unusually often."""


class StudyMoveHere(EncodableText):
    model_config = ConfigDict(extra="forbid")

    version: Annotated[int, Field(ge=0, description="The one the student saw when they confirmed the move.")]
    password: Annotated[
        str | None, Field(min_length=1, description="Only when asked: after unusual switching, or in an exam.")
    ] = None


class StudyMoveOperation(StudyMoveHere):
    """One move, as the operation id remembers it: the device is part of what was asked."""

    browser_key: str
