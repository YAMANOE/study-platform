"""Refusing a request body before all of it is read."""

from collections.abc import Callable, Coroutine
from typing import Any

from fastapi import Request, Response
from fastapi.routing import APIRoute

from .exceptions import ContentTooLargeError


def route_with_body_limit(maximum_bytes: int, refusal: Callable[[], ContentTooLargeError]) -> type[APIRoute]:
    """A route class that raises ``refusal`` for a longer body, for ``APIRouter(route_class=...)``.

    FastAPI reads the whole body before it runs a dependency, so a dependency would be too late. The bytes are
    counted as they arrive, because a chunked request declares no length.
    """

    class BodyLimitedRoute(APIRoute):
        def get_route_handler(self) -> Callable[[Request], Coroutine[Any, Any, Response]]:
            handle = super().get_route_handler()

            async def limited(request: Request) -> Response:
                declared = request.headers.get("Content-Length", "")
                if declared.isdigit() and int(declared) > maximum_bytes:
                    raise refusal()

                body = bytearray()
                async for chunk in request.stream():
                    body += chunk
                    if len(body) > maximum_bytes:
                        raise refusal()
                # Where Request.body() keeps what it read, so the handler finds it and does not read the stream again.
                request._body = bytes(body)

                return await handle(request)

            return limited

    return BodyLimitedRoute
