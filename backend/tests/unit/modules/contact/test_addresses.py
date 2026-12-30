"""One stored form for a number and for an email, however they are typed."""

import pytest

from src.modules.s01_identity.contact.addresses import jordanian_mobile, personal_email
from src.modules.s01_identity.contact.exceptions import EmailInvalidError, PhoneInvalidError


@pytest.mark.parametrize(
    "typed",
    [
        "0791234567",
        "791234567",
        "079 123 4567",
        "(079) 123-4567",
        "+962791234567",
        "+962 79 123 4567",
        "+962 0791234567",
        "00962791234567",
        "962791234567",
        "٠٧٩١٢٣٤٥٦٧",
        "\u202a+962 79 123 4567\u202c",
    ],
)
def test_one_number_in_every_writing(typed: str):
    assert jordanian_mobile(typed) == "+962791234567"


@pytest.mark.parametrize(
    "typed",
    [
        "",
        "065001234",
        "0761234567",
        "079123456",
        "07912345678",
        "+966501234567",
        "+1 791234567",
        "79x1234567",
        "0791234567 0781234567",
    ],
)
def test_what_is_no_jordanian_mobile(typed: str):
    with pytest.raises(PhoneInvalidError) as refused:
        jordanian_mobile(typed)

    assert not typed or typed not in str(refused.value)


def test_an_email_is_kept_in_lower_case():
    assert personal_email("  Yazan.K@Mail.Com ") == "yazan.k@mail.com"


@pytest.mark.parametrize("typed", ["", "yazan", "yazan@", "@mail.com", "yazan@mail", "a b@mail.com", "a@b.com, c@d.com"])
def test_what_is_no_email(typed: str):
    with pytest.raises(EmailInvalidError) as refused:
        personal_email(typed)

    assert not typed or typed not in str(refused.value)
