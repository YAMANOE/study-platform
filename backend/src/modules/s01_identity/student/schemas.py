import uuid
from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field

from ....infrastructure.auth.password_policy import password_policy
from ...common.schemas import EncodableText
from ..user.constants import USERNAME_MAX_LENGTH, USERNAME_PATTERN
from .constants import DEVICE_NAME_MAX_LENGTH, FAMILY_PHONE_PATTERN


class StudentRegister(EncodableText):
    """What a new student sends: no email and no phone is needed (D157)."""

    model_config = ConfigDict(extra="forbid")

    username: Annotated[
        str, Field(min_length=2, max_length=USERNAME_MAX_LENGTH, pattern=USERNAME_PATTERN, examples=["ahmad_11"])
    ]
    password: password_policy.body_field()  # type: ignore[valid-type]
    family_phone: Annotated[str | None, Field(pattern=FAMILY_PHONE_PATTERN, examples=["+962790000000"])] = None


class StudentRead(BaseModel):
    id: uuid.UUID
    username: str
    family_phone: str | None
    created_at: datetime


class DeviceRegister(EncodableText):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    name: Annotated[str, Field(min_length=1, max_length=DEVICE_NAME_MAX_LENGTH, examples=["Phone"])]


class DeviceRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    created_at: datetime


class DeviceList(BaseModel):
    limit: int
    devices: list[DeviceRead]
