import uuid
from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field

from ...common.schemas import EncodableText
from ..study_field.plan import FieldKey
from .constants import DEVICE_NAME_MAX_LENGTH


class StudentRead(BaseModel):
    id: uuid.UUID
    username: str
    name: str
    grade: int
    track: str | None
    """The key of the student's field. Null in grade 11, and where a student of grade 12 was never asked."""
    family_phone: str | None
    family_phone_verified: bool
    email: str | None
    email_verified: bool
    """Only a verified email can recover the account."""
    adult: bool | None
    """What the student said at sign-up. Null on an account from before the question."""
    watermark_code: Annotated[str, Field(examples=["ط-4821375"], description="Drawn faintly over the pages (D123).")]
    created_at: datetime


class FieldChoice(EncodableText):
    model_config = ConfigDict(extra="forbid")

    track: Annotated[FieldKey, Field(description="The key of a field, from ``/study-fields``.", examples=["health"])]


class DeviceRegister(EncodableText):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    name: Annotated[str, Field(min_length=1, max_length=DEVICE_NAME_MAX_LENGTH, examples=["Phone"])]


class DeviceRead(BaseModel):
    id: uuid.UUID
    name: str
    created_at: datetime
    last_activity_at: datetime
    current: bool
    """Whether the request came from this device."""


class DeviceList(BaseModel):
    limit: int
    devices: list[DeviceRead]


class DeviceRemove(EncodableText):
    model_config = ConfigDict(extra="forbid")

    password: Annotated[str, Field(min_length=1, description="The student's current password, typed again (D160).")]


class DeviceRemoval(DeviceRemove):
    """One removal, as the operation id remembers it: the device is part of what was asked."""

    device_id: uuid.UUID


class DeviceRemoved(BaseModel):
    id: uuid.UUID
    sessions_ended: int
    current: bool
    """Whether it was the device in use, whose session is over too."""


class SessionRead(BaseModel):
    id: Annotated[str, Field(description="Names the session. It signs nobody in.")]
    device_id: uuid.UUID | None
    """The registered device it is open on, or null on a browser that is not one."""
    device_name: str
    signed_in_at: datetime
    last_activity_at: datetime
    current: bool
    """Whether it is the session making the request."""
    studying: bool
    """Whether it is on the active study device."""


class SessionList(BaseModel):
    sessions: list[SessionRead]


class SessionsEnd(EncodableText):
    model_config = ConfigDict(extra="forbid")

    password: Annotated[str, Field(min_length=1, description="The student's current password, typed again (D160).")]


class SessionEnding(SessionsEnd):
    """What the operation id remembers. ``session_id`` is null for all the others."""

    session_id: str | None


class SessionsEnded(BaseModel):
    sessions_ended: int
    current: bool
    """Whether the caller's own ended too."""
