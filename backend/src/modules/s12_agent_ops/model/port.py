"""What the program asks of a language model, whichever it is."""

from collections.abc import AsyncIterator, Sequence
from dataclasses import dataclass
from typing import Literal, Protocol


@dataclass(frozen=True)
class Turn:
    role: Literal["system", "user", "assistant"]
    text: str


@dataclass(frozen=True)
class Usage:
    input_tokens: int
    output_tokens: int


@dataclass(frozen=True)
class Piece:
    """A part of the answer as it is written. The last one says how it ended and what it used."""

    text: str = ""
    ended: Literal["complete", "too_long", "refused"] | None = None
    usage: Usage | None = None


@dataclass(frozen=True)
class Prompt:
    turns: Sequence[Turn]
    max_output_tokens: int

    @property
    def characters(self) -> int:
        return sum(len(turn.text) for turn in self.turns)


class ModelError(Exception):
    """The model gave no answer. ``kind`` is a stable name; the message never holds what was sent."""

    def __init__(self, kind: str, *, temporary: bool, detail: str = "") -> None:
        super().__init__(kind)
        self.kind = kind
        self.temporary = temporary
        self.detail = detail
        """The provider's own words, for whoever sets the model up. Never logged: they may repeat what was sent."""


class Model(Protocol):
    adapter: str
    name: str
    input_usd_per_million: float
    output_usd_per_million: float
    thinking_tokens: int
    """What it may write before the answer and is paid for, beside the prompt's ``max_output_tokens``."""
    reads_sheets: bool
    """Whether it can be given a student's handwriting. No real adapter can: ``Turn`` carries words and no picture."""

    def answer(self, prompt: Prompt) -> AsyncIterator[Piece]:
        """The answer piece by piece.

        Raises:
            ModelError: There is none, or it broke off.
        """
        ...


def cost_micros(model: Model, usage: Usage) -> int:
    """Millionths of a US dollar: a price for a million tokens is that many for each token."""
    return round(usage.input_tokens * model.input_usd_per_million + usage.output_tokens * model.output_usd_per_million)


def most_micros(model: Model, prompt: Prompt) -> int:
    """The most a call may cost, before it is made: no tokenizer gives more than about one token for a character."""
    return cost_micros(model, Usage(prompt.characters, prompt.max_output_tokens + model.thinking_tokens))
