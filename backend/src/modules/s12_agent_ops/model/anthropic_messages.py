"""Claude, through Anthropic's own library and its Messages stream.

What the API is like was read in version 2.25.0 of that library (its types, its error classes and its recorded streams):

- the system text is a field of its own, and the first turn is the user's;
- ``message_start`` gives the input tokens, ``content_block_delta`` the words, and ``message_delta`` the reason it ended
  and the output tokens so far; an ``error`` event may come at any moment of a stream that began with 200;
- ``max_tokens`` counts what the model thinks before it writes, and the present models think unless they are told less.

Nothing is sent beyond the prompt: no user id, no metadata, no tools.
"""

import asyncio
import logging
from collections.abc import AsyncIterator, Awaitable
from typing import Any, Literal

import anthropic

from ....infrastructure.logging import get_logger
from .port import ModelError, Piece, Prompt, Usage

logger = get_logger()

ADDRESS = "https://api.anthropic.com"
Ended = Literal["complete", "too_long", "refused"]
ENDS: dict[str, Ended] = {
    "end_turn": "complete",
    "stop_sequence": "complete",
    "max_tokens": "too_long",
    "model_context_window_exceeded": "too_long",
}
THINKING_TOKENS = 3_000
"""Room for thinking on top of the answer's own length. Without it a short answer can be used up before its first word."""

BY_TYPE = {
    "authentication_error": ("key_refused", False),
    "permission_error": ("key_refused", False),
    "billing_error": ("no_credit", False),
    "not_found_error": ("model_not_found", False),
    "rate_limit_error": ("provider_busy", True),
    "overloaded_error": ("provider_overloaded", True),
    "timeout_error": ("timeout", True),
    "api_error": ("provider_error", True),
}
"""The kind an error is written down as, and whether another try may help."""
BY_STATUS = {
    401: "authentication_error",
    402: "billing_error",
    403: "permission_error",
    404: "not_found_error",
    429: "rate_limit_error",
    529: "overloaded_error",
}


class AnthropicModel:
    adapter = "anthropic"
    thinking_tokens = THINKING_TOKENS
    reads_sheets = False

    def __init__(
        self,
        *,
        api_key: str,
        name: str,
        input_usd_per_million: float,
        output_usd_per_million: float,
        first_text_seconds: float,
        effort: str = "low",
        base_url: str = "",
    ) -> None:
        self.name = name
        self.input_usd_per_million = input_usd_per_million
        self.output_usd_per_million = output_usd_per_million
        self._key = api_key
        self._address = base_url or ADDRESS
        self._effort = effort
        self._first_text_seconds = first_text_seconds
        # At DEBUG the library writes each request down whole, and a request holds a student's words.
        for name_of_logger in ("anthropic", "httpx2", "httpcore2"):
            logging.getLogger(name_of_logger).setLevel(logging.WARNING)

    def _body(self, prompt: Prompt) -> dict[str, Any]:
        turns = [turn for turn in prompt.turns if turn.role != "system" and turn.text.strip()]
        while turns and turns[0].role == "assistant":
            turns.pop(0)
        body: dict[str, Any] = {
            "model": self.name,
            "system": "\n\n".join(turn.text for turn in prompt.turns if turn.role == "system"),
            "messages": [{"role": turn.role, "content": turn.text} for turn in turns],
            "max_tokens": prompt.max_output_tokens + self.thinking_tokens,
        }
        if self._effort:
            body["output_config"] = {"effort": self._effort}

        return body

    async def answer(self, prompt: Prompt) -> AsyncIterator[Piece]:
        ended: Ended | None = None
        taken = written = 0
        said = False
        clock = asyncio.get_running_loop().time
        first_text_by = clock() + self._first_text_seconds

        async def in_time(work: Awaitable[Any]) -> Any:
            # The stream is not silent while the model thinks, so waiting for bytes alone would not end it.
            return await work if said else await asyncio.wait_for(work, max(first_text_by - clock(), 0))

        try:
            async with anthropic.AsyncAnthropic(
                api_key=self._key,
                base_url=self._address,
                timeout=anthropic.Timeout(self._first_text_seconds, connect=5.0),
                # The caller tries again itself, and writes each call down with its cost.
                max_retries=0,
            ) as client:
                stream = await in_time(client.messages.create(**self._body(prompt), stream=True))
                while (event := await in_time(anext(stream, None))) is not None:
                    if event.type == "message_start":
                        taken, written = _input(event.message.usage), event.message.usage.output_tokens
                    elif event.type == "content_block_delta" and event.delta.type == "text_delta":
                        said = said or bool(event.delta.text.strip())
                        yield Piece(event.delta.text)
                    elif event.type == "message_delta":
                        written = event.usage.output_tokens
                        if event.usage.input_tokens is not None:
                            taken = _input(event.usage)
                        if reason := event.delta.stop_reason:
                            ended = ENDS.get(reason, "refused")
        except anthropic.APIStatusError as error:
            raise self._refusal(error) from None
        except (anthropic.APITimeoutError, TimeoutError):
            raise ModelError("timeout", temporary=True) from None
        except anthropic.APIConnectionError:
            raise ModelError("connection_lost", temporary=True) from None
        except (anthropic.AnthropicError, ValueError, AttributeError, TypeError):
            raise ModelError("unreadable_answer", temporary=False) from None
        if ended is None:
            raise ModelError("connection_lost", temporary=True)

        usage = Usage(taken, written)
        if not said and ended != "refused":
            # Paid for all the same, so what it used is told first.
            yield Piece(usage=usage)
            raise ModelError("empty_answer", temporary=False)

        yield Piece(ended=ended, usage=usage)

    def _refusal(self, error: anthropic.APIStatusError) -> ModelError:
        """The error by the name the API gives it. In a stream that began well, the status is 200 and says nothing."""
        words = (error.api_message or "").replace(self._key, "[key]")
        known = BY_TYPE.get(error.type or "") or BY_TYPE.get(BY_STATUS.get(error.status_code, ""))
        if error.error_code == "enforced_spend_limit_reached" or "credit balance is too low" in words.lower():
            known = BY_TYPE["billing_error"]
        if known is None and error.status_code < 400:
            known = BY_TYPE["api_error"]
        elif known is None:
            known = f"http_{error.status_code}", error.status_code >= 500
        kind, temporary = known
        # Not the words: they may repeat what was sent. The request id is what Anthropic's support asks for.
        logger.warning(f"Anthropic gave no answer: {kind}, status {error.status_code}, request {error.request_id}")

        return ModelError(kind, temporary=temporary, detail=words)


def _input(usage: Any) -> int:
    """All of it at the full price. Nothing is asked to be cached, so the two parts of the cache are nothing."""
    return int((usage.input_tokens or 0) + (usage.cache_creation_input_tokens or 0) + (usage.cache_read_input_tokens or 0))
