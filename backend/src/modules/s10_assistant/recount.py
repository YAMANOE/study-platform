"""The mathematics of an answer, worked out again by program before a student sees it.

The same checker that follows the book's printed solutions follows what the model wrote: what the question and the cited
passage state is taken as given, and every new relation has to hold in it. What cannot be followed is not shown either.

A formula can be written that takes hours to work out, and a thread cannot be stopped. So it is done in one process of its
own, which is ended at the limit: whoever asks waits a few seconds at most, and no more than one is ever worked out at once.
"""

import atexit
import json
import re
import select
import subprocess
import sys
import threading
from collections.abc import Sequence
from pathlib import Path

from ...infrastructure.logging import get_logger

logger = get_logger()

MAX_LENGTH = 200
MAX_POWER = 12
POWER = re.compile(r"\^\s*\{?\s*-?\s*(\d+)")
TOWER = re.compile(r"\^[^=<>+\-]{0,12}\^|!")
"""A power of a power, or a factorial."""
LIMIT_SECONDS = 2.0
"""Of one formula. Half of the real ones take less than 0.05, and nineteen of twenty less than 0.6 on a busy machine."""
START_SECONDS = 30.0
"""Of a new process, which loads sympy first."""
QUEUE_SECONDS = 4.0
"""How long one waits for another's formula before it is said that this one cannot be told."""

ROOT = Path(__file__).resolve().parents[3]
WORKER = f"{__package__}.recount_worker"


def holds(formula: str, given: Sequence[str], before: Sequence[str]) -> bool:
    """Whether the relation is true of one of the ``given`` texts, after the relations already shown in this answer.

    False too when it cannot be told, or not in time. The texts are taken apart from each other: two examples may both
    speak of ``x``.
    """
    if len(formula) > MAX_LENGTH or TOWER.search(formula) or any(int(one) > MAX_POWER for one in POWER.findall(formula)):
        return False

    return _worker.ask({"formula": formula, "given": list(given) or [""], "before": list(before)}) == "holds"


class _Worker:
    """One process, started when it is first needed and again after it was ended."""

    def __init__(self) -> None:
        self._turn = threading.Lock()
        self._process: subprocess.Popen[str] | None = None

    def ask(self, job: dict[str, object]) -> str | None:
        """Its answer, or ``None`` when there was none in time."""
        if not self._turn.acquire(timeout=QUEUE_SECONDS):
            return None
        try:
            process = self._running()
            if process is None or process.stdin is None:
                return None
            process.stdin.write(json.dumps(job) + "\n")
            process.stdin.flush()
            answer = self._line(process, LIMIT_SECONDS)
        except OSError:
            answer = None
        finally:
            self._turn.release()

        return answer

    def _running(self) -> "subprocess.Popen[str] | None":
        if self._process is not None and self._process.poll() is None:
            return self._process
        self._process = subprocess.Popen(  # noqa: S603
            [sys.executable, "-m", WORKER],
            cwd=ROOT,
            env={"PYTHONPATH": str(ROOT)},
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            bufsize=1,
        )

        return self._process if self._line(self._process, START_SECONDS) == "ready" else None

    def _line(self, process: "subprocess.Popen[str]", seconds: float) -> str | None:
        """Its next line. A process that gives none in time is ended, with whatever it was doing."""
        assert process.stdout is not None
        ready, _, _ = select.select([process.stdout], [], [], seconds)
        line = process.stdout.readline().strip() if ready else ""
        if line:
            return line
        logger.warning("The formula of an answer could not be worked out in time")
        self.end()

        return None

    def end(self) -> None:
        if self._process is not None:
            self._process.kill()
            self._process.wait()
            self._process = None


_worker = _Worker()
atexit.register(_worker.end)
