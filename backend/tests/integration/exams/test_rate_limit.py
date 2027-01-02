"""The request limit of the platform and an exam answered fast: nobody is cut off, and nothing is lost past it."""

import itertools
from collections import Counter
from uuid import uuid4

import pytest
from httpx import Response

from src.infrastructure.config.settings import settings
from src.infrastructure.ratelimit.settings import RateLimitSettings
from tests.integration.entitlements.helpers import said
from tests.integration.exams.conftest import Publish
from tests.integration.exams.helpers import Seat, question

QUESTIONS = 20
WINDOWS = itertools.count(86_400, 7)


@pytest.fixture
def default_limit(phone: Seat, monkeypatch: pytest.MonkeyPatch) -> int:
    """The limit a deployment has when it sets none. The window is made long, so that a test never crosses into the next:
    everything it sends counts as sent in one minute. Each test has a length of its own, and so counters of its own.
    """
    limit = int(RateLimitSettings.model_fields["DEFAULT_RATE_LIMIT_LIMIT"].default)
    monkeypatch.setattr(settings, "RATE_LIMITER_ENABLED", True)
    monkeypatch.setattr(settings, "DEFAULT_RATE_LIMIT_LIMIT", limit)
    monkeypatch.setattr(settings, "DEFAULT_RATE_LIMIT_PERIOD", next(WINDOWS))

    return limit


async def test_a_whole_exam_in_one_minute_is_not_cut_off(phone: Seat, publish: Publish, default_limit: int):
    """Every question opened, answered, changed, marked and unmarked, with the contact of every five seconds."""
    await publish(id="FAST", questions=[question(number) for number in range(1, QUESTIONS + 1)])
    await phone.start("FAST")
    sent: Counter[str] = Counter()

    def took(what: str, answer: Response) -> None:
        assert answer.status_code == 200, (what, sent, answer.text)
        sent[what] += 1

    for number in range(1, QUESTIONS + 1):
        name = f"q{number}"
        took("presence", await phone.here(viewing=name))
        took("answers", await phone.choose(name, "b"))
        took("answers", await phone.choose(name, "a"))
        took("marks", await phone.mark(name))
        took("marks", await phone.mark(name, False))
    for _ in range(60 // 5):
        took("presence", await phone.here(viewing="q1"))
    took("submit", await phone.submit())

    # Each address has a budget of its own. This is the most that any of them used.
    assert sent == {"presence": 32, "answers": 40, "marks": 40, "submit": 1}
    assert max(sent.values()) * 2 <= default_limit
    assert (await phone.result()).json()["score"] == QUESTIONS


async def test_past_the_limit_a_choice_waits_and_is_not_lost(phone: Seat, default_limit: int, monkeypatch: pytest.MonkeyPatch):
    await phone.start()
    for turn in range(default_limit):
        assert (await phone.choose("q1", "ab"[turn % 2])).status_code == 200, turn
    operation = uuid4()

    refused = await phone.choose("q1", "c", 1000, operation)

    assert refused.status_code == 429
    assert int(refused.headers["Retry-After"]) > 0
    # The paper, the clock and the submission have budgets of their own, so the exam goes on.
    assert (await phone.here()).status_code == 200
    assert (await phone.mark("q1")).status_code == 200
    assert (await phone.open()).json()["answers"][0]["option_id"] == "b"

    # The next minute: the same request, as the page sends it again.
    monkeypatch.setattr(settings, "DEFAULT_RATE_LIMIT_LIMIT", default_limit * 2)
    assert (await phone.choose("q1", "c", 1000, operation)).status_code == 200
    assert said(await phone.submit())[0] == 200
    assert (await phone.result()).json()["questions"][0]["option_id"] == "c"
