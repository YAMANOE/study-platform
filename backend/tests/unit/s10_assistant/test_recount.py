"""A formula of an answer is worked out again, and a hostile one costs a bounded time and leaves nothing running."""

import threading
import time
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor

import pytest

from src.modules.s10_assistant import recount
from src.modules.s10_assistant.recount import holds

GIVEN = ["أحل المعادلة $2x+3=11$"]
HOSTILE = {"formula": "(x+1)^{99}=x^{99}", "given": [""], "before": []}


@pytest.fixture(autouse=True)
def ended() -> Iterator[None]:
    yield
    recount._worker.end()


@pytest.mark.parametrize(
    ("formula", "true"),
    [("2x=8", True), ("2x=9", False), ("3+4=7", True), ("3+4=8", False), ("(a+b)^2=a^2+2ab+b^2", True), ("a=b", False)],
)
def test_what_follows_holds_and_nothing_else(formula: str, true: bool):
    assert holds(formula, GIVEN, []) is true


def test_a_step_may_follow_from_the_one_before():
    assert holds("x=4", GIVEN, ["2x=8"]) is True


@pytest.mark.parametrize(
    "formula",
    ["(x+1)^{99}=x^{99}", "x^13=1", "9^{9^9}=1", "2^{2^{x}}=1", "99!=1", "x^{ -40}=1", "x=" + "1+" * 200 + "1"],
)
def test_what_is_too_heavy_is_not_even_begun(formula: str, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(recount._worker, "ask", lambda job: pytest.fail("it was begun"))

    assert holds(formula, GIVEN, []) is False


def test_one_that_runs_on_is_ended_and_the_next_is_answered(monkeypatch: pytest.MonkeyPatch):
    assert holds("2x=8", GIVEN, [])
    process = recount._worker._process
    assert process is not None
    monkeypatch.setattr(recount, "LIMIT_SECONDS", 0.5)

    began = time.monotonic()
    assert recount._worker.ask(HOSTILE) is None

    assert time.monotonic() - began < 3
    assert process.poll() is not None, "the process is gone, and not only left behind"
    monkeypatch.setattr(recount, "LIMIT_SECONDS", 10.0)
    assert holds("2x=8", GIVEN, [])


def test_many_at_once_wait_a_bounded_time_and_pile_up_nothing(monkeypatch: pytest.MonkeyPatch):
    assert holds("2x=8", GIVEN, [])
    monkeypatch.setattr(recount, "LIMIT_SECONDS", 0.3)
    monkeypatch.setattr(recount, "START_SECONDS", 0.3)
    monkeypatch.setattr(recount, "QUEUE_SECONDS", 0.5)
    threads = threading.active_count()

    began = time.monotonic()
    with ThreadPoolExecutor(8) as pool:
        assert list(pool.map(recount._worker.ask, [HOSTILE] * 8)) == [None] * 8

    assert time.monotonic() - began < 8
    assert threading.active_count() == threads
    assert recount._worker._process is None


def test_the_process_is_given_nothing_of_the_program(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("MODEL_API_KEY", "not-a-real-one")
    assert holds("2x=8", GIVEN, [])
    process = recount._worker._process
    assert process is not None

    with open(f"/proc/{process.pid}/environ") as file:
        assert "MODEL_API_KEY" not in file.read()
