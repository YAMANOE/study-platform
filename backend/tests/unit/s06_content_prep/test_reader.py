"""The fake answers below were written by hand from the documented format. The real API was never called."""

import asyncio
import json
from typing import Any

import httpx
import pytest

from src.modules.s06_content_prep.reader import GeminiPageReader, ReaderError, response_schema

from .raw_fixture import raw_page

ROWS = [
    {"key": "ex1", "type": "example", "anchors": "0", "text": "مثال"},
    {"key": "ex1.s1", "type": "step", "anchors": "1 + 2", "text": "$y=2x$", "options": {"reason": "السبب"}},
]


def _answer(rows: Any, finish: str = "STOP") -> dict[str, Any]:
    return {
        "candidates": [{"content": {"role": "model", "parts": [{"text": json.dumps({"rows": rows})}]}, "finishReason": finish}],
        "usageMetadata": {"promptTokenCount": 100, "candidatesTokenCount": 20, "thoughtsTokenCount": 5},
        "modelVersion": "fake-model-001",
    }


def _read(status: int, payload: Any, seen: list[httpx.Request] | None = None) -> Any:
    def handle(request: httpx.Request) -> httpx.Response:
        if seen is not None:
            seen.append(request)
        return httpx.Response(status, json=payload)

    async def run() -> Any:
        async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as client:
            return await GeminiPageReader(client, api_key="fake-key", model="fake-model").read(b"png", raw_page())

    return asyncio.run(run())


def test_request_carries_image_lines_and_schema_and_the_key_only_in_a_header() -> None:
    seen: list[httpx.Request] = []
    _read(200, _answer(ROWS), seen)
    body = json.loads(seen[0].content)
    assert seen[0].url.path == "/v1/models/fake-model:generateContent"
    assert seen[0].headers["x-goog-api-key"] == "fake-key"
    assert "fake-key" not in str(seen[0].url) and "fake-key" not in seen[0].content.decode()
    image, listing = body["contents"][0]["parts"]
    assert image["inlineData"] == {"mimeType": "image/png", "data": "cG5n"}
    assert [line["n"] for line in json.loads(listing["text"])["lines"]] == [0, 1, 2, 3]
    assert body["generationConfig"]["responseJsonSchema"] == response_schema()


def test_answer_becomes_a_record_with_positions_from_the_pdf() -> None:
    reading = _read(200, _answer(ROWS))
    assert reading.record.reader == "fake-model-001"
    assert reading.record.elements[1].bbox == (0.1, 0.2, 0.8, 0.22)
    assert (reading.usage.input_tokens, reading.usage.output_tokens) == (100, 25)


@pytest.mark.parametrize(
    ("status", "payload"),
    [
        (429, {}),
        (200, {"promptFeedback": {"blockReason": "OTHER"}}),
        (200, _answer(ROWS, finish="MAX_TOKENS")),
        (200, _answer([])),
        (200, _answer([{"key": "p1"}])),
        (200, _answer([{"key": "p1", "type": "paragraph", "anchors": "99", "text": "x"}])),
        (200, _answer([{"key": "p1", "type": "paragraph", "anchors": "1", "text": "x ¦ y"}])),
        (200, _answer([{"key": "p1", "type": "paragraph", "anchors": "1", "text": "x", "options": {"bbox": "1"}}])),
    ],
)
def test_no_partial_record_is_returned(status: int, payload: Any) -> None:
    with pytest.raises(ReaderError):
        _read(status, payload)


def test_model_name_must_be_given() -> None:
    with pytest.raises(ValueError, match="required"):
        GeminiPageReader(httpx.AsyncClient(), api_key="k", model="")
