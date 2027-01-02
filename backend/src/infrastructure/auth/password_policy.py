"""The password policy every password-writing path enforces, built from settings."""

from crudauth import PasswordPolicy
from crudauth.password import PasswordContext

from ..config.settings import settings


def refuse_the_username(password: str, context: PasswordContext) -> None:
    """Refuse a password that is the account's username, in whatever case.

    Raises:
        ValueError: The two are the same.
    """
    if context.username is not None and password.casefold() == context.username.casefold():
        raise ValueError("Password should not be the username")


password_policy = PasswordPolicy(
    min_length=settings.PASSWORD_MIN_LENGTH,
    require_uppercase=settings.PASSWORD_REQUIRE_UPPERCASE,
    require_lowercase=settings.PASSWORD_REQUIRE_LOWERCASE,
    require_digit=settings.PASSWORD_REQUIRE_DIGIT,
    require_special=settings.PASSWORD_REQUIRE_SPECIAL,
    validators=[refuse_the_username],
)


async def validate_first_password(password: str, *, username: str | None) -> None:
    """Check the password of an account that has no row yet.

    crudauth's ``validate_password`` reads the username from the account's row, so on its own it
    can't compare the two before the row exists.

    Raises:
        PasswordPolicyException: The password breaks a rule (422).
    """
    await password_policy.enforce(password, PasswordContext(source="register", username=username))
