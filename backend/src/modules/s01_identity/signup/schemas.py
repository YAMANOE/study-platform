from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from ....infrastructure.auth.password_policy import password_policy
from ...common.schemas import EncodableText
from ..consent.constants import TOKEN_MAX_LENGTH
from ..contact.constants import EMAIL_INPUT_MAX_LENGTH, PHONE_INPUT_MAX_LENGTH, Channel
from ..contact.schemas import CodeSent, TypedCode
from ..student.constants import DISPLAY_NAME_MIN_LENGTH
from ..study_field.plan import GRADE_WITH_FIELDS, FieldKey
from ..user.constants import NAME_MAX_LENGTH, USERNAME_MAX_LENGTH, USERNAME_PATTERN

Username = Annotated[str, Field(min_length=2, max_length=USERNAME_MAX_LENGTH, pattern=USERNAME_PATTERN, examples=["ahmad_11"])]
Phone = Annotated[
    str,
    Field(
        min_length=1,
        max_length=PHONE_INPUT_MAX_LENGTH,
        examples=["079 123 4567"],
        description="A Jordanian mobile number, written in any usual way.",
    ),
]
Email = Annotated[str, Field(min_length=1, max_length=EMAIL_INPUT_MAX_LENGTH, examples=["ahmad@example.com"])]


class UsernameAsk(EncodableText):
    model_config = ConfigDict(extra="forbid")

    username: Username


class UsernameState(BaseModel):
    available: bool


class SignupStart(EncodableText):
    """Step 1. The phone and the email are both required: a student without an email does not register."""

    model_config = ConfigDict(extra="forbid")

    username: Username
    password: password_policy.body_field()  # type: ignore[valid-type]
    family_phone: Phone
    email: Email
    channel: Annotated[Channel, Field(description="Where the first code goes.")] = Channel.WHATSAPP


class SignupStarted(BaseModel):
    expires_at: datetime
    code: CodeSent


class SignupStartedRead(SignupStarted):
    signup_token: str
    """Everything after this step needs it. Whoever has it can finish this sign-up."""


class SignupToken(EncodableText):
    model_config = ConfigDict(extra="forbid")

    signup_token: Annotated[str, Field(min_length=1, max_length=TOKEN_MAX_LENGTH)]


class SignupState(BaseModel):
    family_phone_verified: bool
    email_verified: bool
    ready_to_finish: bool
    expires_at: datetime


class SignupRead(SignupState):
    """What the holder of the token typed, for a page that was opened again."""

    username: str
    family_phone: str
    email: str


class SignupCodeAsk(SignupToken):
    channel: Channel


class SignupCodeConfirm(SignupToken):
    code: TypedCode


class SignupContactChange(SignupToken):
    family_phone: Phone | None = None
    email: Email | None = None
    channel: Annotated[
        Channel | None, Field(description="Where the new code goes. Left out: to the number if it changed, else the email.")
    ] = None

    @model_validator(mode="after")
    def something_changes(self) -> "SignupContactChange":
        if self.family_phone is None and self.email is None:
            raise ValueError("nothing to change")

        return self


class SignupFinish(SignupToken):
    """Step 3."""

    name: Annotated[
        str,
        StringConstraints(strip_whitespace=True, min_length=DISPLAY_NAME_MIN_LENGTH, max_length=NAME_MAX_LENGTH),
        Field(description="The name shown to the student.", examples=["أحمد"]),
    ]
    grade: Annotated[Literal[11, 12], Field(examples=[11])]
    adult: Annotated[bool, Field(strict=True, description="The student says they are 18 or older. It gives no consent.")]
    track: Annotated[
        FieldKey | None,
        Field(description="The key of the student's field, from ``/study-fields``. Grade 12 has to send it, grade 11 may not."),
    ] = None

    @model_validator(mode="after")
    def field_goes_with_the_grade(self) -> "SignupFinish":
        if (self.grade == GRADE_WITH_FIELDS) != (self.track is not None):
            raise ValueError("a student of grade 12 chooses a field, and one of grade 11 has none")

        return self
