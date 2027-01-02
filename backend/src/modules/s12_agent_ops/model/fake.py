"""A model that is no model: the same words for the same question. For tests, and for building screens without a key."""

import asyncio
import json
from collections.abc import AsyncIterator, Callable
from dataclasses import dataclass, field

from .port import ModelError, Piece, Prompt, Usage

PIECE = 12
"""Characters at a time, so a formula and a source number arrive in parts as they do from a real one."""

LONGEST_LINE = 200

Script = str | ModelError | Callable[[Prompt], str]


def first_sources(prompt: Prompt) -> str:
    """Says it is a stand-in, and reads the first line of the first things it was given, each with its number."""
    lines = []
    for source in json.loads(prompt.turns[-1].text)["sources"][:3]:
        line = source["text"].split("\n")[0].split(". ")[0].rstrip(" .:؟!")
        if len(line) <= LONGEST_LINE and line.count("$") % 2 == 0:
            lines.append(f"من كتابك: {line} [[{source['n']}]].")

    return f"ردّ تجريبي بلا نموذج. {' '.join(lines)}" if lines else "NO_SOURCE"


CORRECT_SHEET = "correct_sheet"
SAMPLE_REASON = "نتيجة تجريبية: هنا يظهر سبب أول خطأ في سطر الطالب."


def sample_correction(prompt: Prompt) -> str:
    """A correction made up from the number of lines alone, so that each face of the result can be seen.

    One line is all right, two are right as far as they go, and of three or more the third is the first mistake.
    """
    asked = json.loads(prompt.turns[-1].text)
    count, steps = len(asked["lines"]), len(asked["model_steps"])
    verdicts = {1: ["right"], 2: ["right", "unfinished"]}.get(
        count, ["right", "right", "first_wrong", *["follows_wrong"] * (count - 3)]
    )
    lines = [
        {
            "line": number,
            "verdict": verdict,
            "reason": SAMPLE_REASON if verdict == "first_wrong" else None,
            "model_step": min(number, steps) or None,
        }
        for number, verdict in enumerate(verdicts, start=1)
    ]

    return json.dumps({"lines": lines, "complete": count != 2}, ensure_ascii=False)


def stand_in(prompt: Prompt) -> str:
    asked = json.loads(prompt.turns[-1].text)

    return sample_correction(prompt) if asked.get("task") == CORRECT_SHEET else first_sources(prompt)


@dataclass
class FakeModel:
    """Answers with the next of ``script``, and with ``stand_in`` once it is used up."""

    script: list[Script] = field(default_factory=list)
    wait_before: float = 0
    wait_between: float = 0
    breaks_after: int | None = None
    """Characters after which the connection is lost."""
    asked: list[Prompt] = field(default_factory=list)
    adapter: str = "fake"
    name: str = "fake"
    input_usd_per_million: float = 1.0
    output_usd_per_million: float = 1.0
    thinking_tokens: int = 0
    reads_sheets: bool = True

    def will_say(self, *script: Script) -> None:
        self.script.extend(script)

    async def answer(self, prompt: Prompt) -> AsyncIterator[Piece]:
        self.asked.append(prompt)
        line: Script = self.script.pop(0) if self.script else stand_in
        await asyncio.sleep(self.wait_before)
        if isinstance(line, ModelError):
            raise line
        text = line(prompt) if callable(line) else line
        limit = prompt.max_output_tokens * 4
        for start in range(0, min(len(text), limit), PIECE):
            if self.breaks_after is not None and start >= self.breaks_after:
                raise ModelError("connection_lost", temporary=True)
            yield Piece(text[start : min(start + PIECE, limit)])
            await asyncio.sleep(self.wait_between)
        used = Usage(prompt.characters // 3, min(len(text), limit) // 3 + 1)
        yield Piece(ended="too_long" if len(text) > limit else "complete", usage=used)

    @property
    def last_asked(self) -> Prompt:
        return self.asked[-1]
