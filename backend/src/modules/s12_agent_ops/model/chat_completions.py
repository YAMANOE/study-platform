"""One real adapter: the Chat Completions stream, which OpenAI documents and several other providers also serve.

It names no provider. The address, the key, the model and its prices come from the environment, and without any of
them it does not start. ``store: false`` is always sent; what a provider keeps beyond that is in its terms.
"""

import json
from collections.abc import AsyncIterator
from typing import Any

import httpx

from .port import ModelError, Piece, Prompt, Usage

ENDS = {"stop": "complete", "length": "too_long", "content_filter": "refused"}


class ChatCompletionsModel:
    adapter = "chat_completions"
    thinking_tokens = 0
    reads_sheets = False

    def __init__(
        self,
        *,
        base_url: str,
        api_key: str,
        name: str,
        input_usd_per_million: float,
        output_usd_per_million: float,
        first_text_seconds: float,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.name = name
        self.input_usd_per_million = input_usd_per_million
        self.output_usd_per_million = output_usd_per_million
        self._url = f"{base_url.rstrip('/')}/chat/completions"
        self._headers = {"Authorization": f"Bearer {api_key}"}
        self._timeout = httpx.Timeout(first_text_seconds, connect=5.0)
        self._transport = transport

    def _body(self, prompt: Prompt) -> dict[str, Any]:
        return {
            "model": self.name,
            "messages": [{"role": turn.role, "content": turn.text} for turn in prompt.turns],
            "max_completion_tokens": prompt.max_output_tokens,
            "stream": True,
            "stream_options": {"include_usage": True},
            "store": False,
        }

    async def answer(self, prompt: Prompt) -> AsyncIterator[Piece]:
        ended: Any = None
        usage: Usage | None = None
        try:
            async with (
                httpx.AsyncClient(timeout=self._timeout, transport=self._transport) as client,
                client.stream("POST", self._url, headers=self._headers, json=self._body(prompt)) as response,
            ):
                if response.status_code != 200:
                    raise _refusal(response.status_code)
                async for line in response.aiter_lines():
                    if not line.startswith("data:"):
                        continue
                    data = line.removeprefix("data:").strip()
                    if data == "[DONE]":
                        break
                    chunk = json.loads(data)
                    if chunk.get("error"):
                        raise ModelError("provider_error", temporary=True)
                    if used := chunk.get("usage"):
                        usage = Usage(used["prompt_tokens"], used["completion_tokens"])
                    for choice in chunk.get("choices") or ():
                        if text := (choice.get("delta") or {}).get("content"):
                            yield Piece(text)
                        if (choice.get("delta") or {}).get("refusal"):
                            ended = "refused"
                        if reason := choice.get("finish_reason"):
                            ended = ended or ENDS.get(reason, "refused")
        except httpx.TimeoutException as error:
            raise ModelError("timeout", temporary=True) from error
        except httpx.HTTPError as error:
            raise ModelError("connection_lost", temporary=True) from error
        except (json.JSONDecodeError, KeyError, TypeError) as error:
            raise ModelError("unreadable_answer", temporary=False) from error
        if ended is None:
            raise ModelError("connection_lost", temporary=True)

        yield Piece(ended=ended, usage=usage)


def _refusal(status: int) -> ModelError:
    if status in (401, 403):
        return ModelError("key_refused", temporary=False)
    if status == 429:
        return ModelError("provider_busy", temporary=True)

    return ModelError(f"http_{status}", temporary=status >= 500)
