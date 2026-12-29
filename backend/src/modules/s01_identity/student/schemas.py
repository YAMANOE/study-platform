import uuid
from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from ....infrastructure.auth.password_policy import password_policy
from ...common.schemas import EncodableText
from ..user.constants import NAME_MAX_LENGTH, USERNAME_MAX_LENGTH, USERNAME_PATTERN
from .constants import DEVICE_NAME_MAX_LENGTH, DISPLAY_NAME_MIN_LENGTH, FAMILY_PHONE_PATTERN, TRACK_MAX_LENGTH


class StudentRegister(EncodableText):
    """What a new student sends: no email and no phone is needed (D157)."""

    model_config = ConfigDict(extra="forbid")

    username: Annotated[
        str, Field(min_length=2, max_length=USERNAME_MAX_LENGTH, pattern=USERNAME_PATTERN, examples=["ahmad_11"])
    ]
    password: password_policy.body_field()  # type: ignore[valid-type]
    name: Annotated[
        str,
        StringConstraints(strip_whitespace=True, min_length=DISPLAY_NAME_MIN_LENGTH, max_length=NAME_MAX_LENGTH),
        Field(description="The name shown to the student.", examples=["أحمد"]),
    ]
    grade: Annotated[Literal[11, 12], Field(examples=[11])]
    track: Annotated[
        str | None,
        StringConstraints(strip_whitespace=True, min_length=1, max_length=TRACK_MAX_LENGTH),
        Field(description="Free text until the list of tracks is decided."),
    ] = None
    family_phone: Annotated[str | None, Field(pattern=FAMILY_PHONE_PATTERN, examples=["+962790000000"])] = None


class StudentRead(BaseModel):
    id: uuid.UUID
    username: str
    name: str
    grade: int
    track: str | None
    family_phone: str | None
    watermark_code: Annotated[str, Field(examples=["ط-4821375"], description="Drawn faintly over the pages (D123).")]
    created_at: datetime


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
