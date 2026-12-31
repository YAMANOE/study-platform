"""A stand-in for Anthropic's Messages stream: a real server on this machine that replays the documented events.

The shapes are those of the library's own recorded streams (anthropic-sdk-python, ``tests/lib/streaming/fixtures``) and of
its error classes. It is no model, and that the real service answers this way is not proven by it.
"""

import asyncio
import json
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from typing import Any

KEY = "sk-ant-PLANTED-key-nobody-has-0123456789"
"""Recognisable, so a test can look for it where it must never be."""


def event(name: str, **data: Any) -> str:
    return f"event: {name}\ndata: {json.dumps({'type': name, **data}, ensure_ascii=False)}\n\n"


def begun(input_tokens: int = 200) -> str:
    message = {
        "id": "msg_1",
        "type": "message",
        "role": "assistant",
        "content": [],
        "model": "claude-haiku-5-5",
        "stop_reason": None,
        "stop_sequence": None,
        "usage": {"input_tokens": input_tokens, "output_tokens": 1},
    }
    return event("message_start", message=message)


def thought() -> str:
    """What the present models do first, with its words left out."""
    return (
        event("content_block_start", index=0, content_block={"type": "thinking", "thinking": "", "signature": ""})
        + event("content_block_delta", index=0, delta={"type": "signature_delta", "signature": "c2lnbmVk"})
        + event("content_block_stop", index=0)
    )


def text(*parts: str) -> str:
    deltas = [event("content_block_delta", index=1, delta={"type": "text_delta", "text": part}) for part in parts]
    return (
        event("content_block_start", index=1, content_block={"type": "text", "text": ""})
        + event("ping")
        + "".join(deltas)
        + event("content_block_stop", index=1)
    )


def ended(reason: str = "end_turn", output_tokens: int = 60) -> str:
    return event(
        "message_delta", delta={"stop_reason": reason, "stop_sequence": None}, usage={"output_tokens": output_tokens}
    ) + event("message_stop")


def whole(*parts: str) -> str:
    return begun() + thought() + text(*parts) + ended()


def error_body(kind: str, message: str = "no", **details: Any) -> dict[str, Any]:
    return {"type": "error", "error": {"type": kind, "message": message, "details": details or None}, "request_id": "req_1"}


def broken(kind: str) -> str:
    """An error inside a stream that began with 200."""
    return f"event: error\ndata: {json.dumps(error_body(kind))}\n\n"


@dataclass
class Reply:
    body: str | dict[str, Any]
    status: int = 200
    wait: float = 0
    """Seconds before anything is sent."""
    wait_after: str | None = None
    """Send up to and with this part, then only pings for as long as anyone listens."""
    cut: bool = False
    """Close the connection without the end HTTP asks for."""


@dataclass
class MessagesApi:
    """Answers with the next of ``replies``, and with the last one from then on."""

    replies: list[Reply] = field(default_factory=list)
    asked: list[dict[str, Any]] = field(default_factory=list)
    headers: list[dict[str, str]] = field(default_factory=list)
    paths: list[str] = field(default_factory=list)
    url: str = ""

    def will(self, *replies: Reply | str) -> None:
        self.replies.extend(Reply(one) if isinstance(one, str) else one for one in replies)

    async def _serve(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        try:
            head = (await reader.readuntil(b"\r\n\r\n")).decode()
            first, *lines = head.strip().split("\r\n")
            headers = {name.lower(): value for name, value in (line.split(": ", 1) for line in lines)}
            self.paths.append(first.split(" ")[1])
            self.headers.append(headers)
            self.asked.append(json.loads(await reader.readexactly(int(headers["content-length"]))))
            reply = self.replies.pop(0) if len(self.replies) > 1 else self.replies[0]
            await asyncio.sleep(reply.wait)
            await self._send(writer, reply)
        except (ConnectionError, asyncio.IncompleteReadError):
            pass
        finally:
            writer.close()

    async def _send(self, writer: asyncio.StreamWriter, reply: Reply) -> None:
        if isinstance(reply.body, dict):
            body = json.dumps(reply.body).encode()
            head = f"HTTP/1.1 {reply.status} X\r\ncontent-type: application/json\r\nrequest-id: req_1\r\n"
            writer.write(f"{head}content-length: {len(body)}\r\nconnection: close\r\n\r\n".encode() + body)
            await writer.drain()
            return

        async def part(words: str) -> None:
            data = words.encode()
            writer.write(f"{len(data):x}\r\n".encode() + data + b"\r\n")
            await writer.drain()

        writer.write(
            f"HTTP/1.1 {reply.status} X\r\ncontent-type: text/event-stream\r\nrequest-id: req_1\r\n"
            "transfer-encoding: chunked\r\nconnection: close\r\n\r\n".encode()
        )
        if reply.wait_after is not None:
            await part(reply.wait_after)
            while not writer.is_closing():
                await asyncio.sleep(0.05)
                await part(event("ping"))
        for one in reply.body.split("\n\n"):
            if one:
                await part(f"{one}\n\n")
        if not reply.cut:
            writer.write(b"0\r\n\r\n")
            await writer.drain()


@asynccontextmanager
async def messages_api() -> AsyncIterator[MessagesApi]:
    api = MessagesApi()
    server = await asyncio.start_server(api._serve, "127.0.0.1", 0)
    api.url = f"http://127.0.0.1:{server.sockets[0].getsockname()[1]}"
    try:
        yield api
    finally:
        server.close()
