"""What a student may write about themselves or others and no model needs."""

import re

PRIVATE = (
    (re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+"), "[بريد محذوف]"),
    (re.compile(r"(?:https?://|www\.)\S+"), "[رابط محذوف]"),
    (re.compile(r"(?<![\d.])\+?[\d٠-٩](?:[ -]?[\d٠-٩]){8,}(?![\d.])"), "[رقم محذوف]"),
)


def without_private(text: str, *, mark: bool = True) -> str:
    """The text without what could name or reach a person: an email, a link, a phone or an identity number."""
    for pattern, instead in PRIVATE:
        text = pattern.sub(instead if mark else " ", text)

    return text
