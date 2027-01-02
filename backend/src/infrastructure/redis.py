"""A factory for the Redis clients features own, and the URLs that name them."""

import asyncio
from typing import Any
from urllib.parse import quote

from redis.asyncio import Connection, ConnectionPool, Redis
from redis.exceptions import ConnectionError as RedisConnectionError


class _QueuedPool(ConnectionPool):
    """With every connection in use a caller waits in line for one.

    redis-py's plain pool raises at once instead, and then a class signing in together reads as a limiter that is down.
    Its ``BlockingConnectionPool`` waits, but not in line: whoever just gave a connection back takes it again first, and
    a flood of sign-ins leaves everybody else waiting until they give up.
    """

    def __init__(self, *, max_connections: int, wait: int, **connection: Any) -> None:
        super().__init__(max_connections=max_connections, **connection)
        self._places = asyncio.Semaphore(max_connections)
        self._wait = wait

    async def get_connection(self, command_name: Any = None, *keys: Any, **options: Any) -> Connection:
        try:
            async with asyncio.timeout(self._wait):
                await self._places.acquire()
        except TimeoutError as error:
            raise RedisConnectionError("No connection came free in time.") from error

        # One that cannot connect is handed to ``release`` by this very call, and the place with it.
        connection: Connection = await super().get_connection()

        return connection

    async def release(self, connection: Any) -> None:
        try:
            await super().release(connection)
        finally:
            self._places.release()


def make_redis_client(host: str, port: int, db: int, password: str | None, pool_size: int, timeout: int) -> Redis:
    """A pooled async Redis client. Each feature builds its own and closes it in its lifecycle."""
    return Redis.from_pool(
        _QueuedPool(
            host=host,
            port=port,
            db=db,
            password=password,
            socket_timeout=timeout,
            max_connections=pool_size,
            wait=timeout,
            decode_responses=False,
        )
    )


def redis_url(host: str, port: int, db: int, password: str | None) -> str:
    """A Redis URL with the password escaped, so one containing ``@`` or ``/`` still parses."""
    credentials = f":{quote(password, safe='')}@" if password else ""

    return f"redis://{credentials}{host}:{port}/{db}"
