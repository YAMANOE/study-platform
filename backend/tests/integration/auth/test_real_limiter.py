"""The page limit and the sign-in lockout on a real Redis, with more calls under way than the client has connections.

The other tests count in memory, which is never busy: what a full pool does can only be seen here.
"""

import shutil
import socket
import subprocess
import time
import uuid
from asyncio import Event, create_task, gather, sleep
from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager
from pathlib import Path

import pytest
from crudauth import get_password_hash_async
from crudauth.ratelimit import redis_rate_limiter
from httpx import AsyncClient
from redis.asyncio import Redis
from redis.exceptions import ConnectionError as RedisConnectionError
from sqlalchemy.ext.asyncio import AsyncSession

from src.infrastructure.auth.lockout import DeviceLockout, known_device
from src.infrastructure.auth.setup import auth
from src.infrastructure.config.settings import settings
from src.infrastructure.redis import make_redis_client
from src.modules.s01_identity.user.models import User
from src.modules.s05_library.exceptions import PagesNotCountedError, PagesOfTheDayError
from src.modules.s05_library.limits import count_page
from tests.integration.identity.helpers import Browser
from tests.integration.skeleton.test_students import PASSWORD

CONNECTIONS = 10
PIPELINE = Redis.pipeline
"""Kept from before ``patch_redis_pipeline_for_tests`` replaces it."""


@pytest.fixture(scope="module")
def server(tmp_path_factory: pytest.TempPathFactory) -> Iterator[int]:
    """A Redis of its own on a free port, in memory alone."""
    if (program := shutil.which("redis-server")) is None:
        pytest.skip("redis-server is not installed")
    with socket.socket() as free:
        free.bind(("127.0.0.1", 0))
        port = free.getsockname()[1]
    where: Path = tmp_path_factory.mktemp("redis")
    running = subprocess.Popen(
        [program, "--port", str(port), "--bind", "127.0.0.1", "--dir", str(where), "--save", "", "--appendonly", "no"],
        stdout=subprocess.DEVNULL,
    )
    try:
        for _ in range(100):
            with socket.socket() as asked:
                if asked.connect_ex(("127.0.0.1", port)) == 0:
                    break
            time.sleep(0.05)
        yield port
    finally:
        running.terminate()
        running.wait()


@pytest.fixture
async def redis(server: int, monkeypatch: pytest.MonkeyPatch) -> AsyncIterator[Redis]:
    """The limiter's own client, as the application makes it, behind the page limit and the lockout."""
    monkeypatch.setattr(Redis, "pipeline", PIPELINE)
    client = make_redis_client("127.0.0.1", server, 0, None, CONNECTIONS, 5)
    await client.flushall()
    counters = redis_rate_limiter(client=client)
    monkeypatch.setattr(auth.runtime, "rate_limiter", counters)
    monkeypatch.setattr(auth.runtime.lockout, "backend", counters)
    yield client
    await client.aclose()


@asynccontextmanager
async def junk_sign_ins(at_once: int) -> AsyncIterator[None]:
    """Somebody who keeps trying names nobody has."""
    over = Event()

    async def tries() -> None:
        while not over.is_set():
            await lockout().check_and_record("198.18.0.7", uuid.uuid4().hex)
            await sleep(0)

    going = [create_task(tries()) for _ in range(at_once)]
    try:
        yield
    finally:
        over.set()
        await gather(*going)


def lockout() -> DeviceLockout:
    found = auth.runtime.lockout
    assert isinstance(found, DeviceLockout)

    return found


async def opens(student: uuid.UUID, page: int) -> bool:
    try:
        await count_page(student, "BOOK", page)
    except PagesOfTheDayError:
        return False

    return True


async def test_a_full_day_stays_full_while_the_limiter_is_busy(redis: Redis, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(settings, "LIBRARY_PAGES_A_DAY", 5)
    student = uuid.uuid4()
    assert [await opens(student, page) for page in range(6)] == [True] * 5 + [False]

    async with junk_sign_ins(40):
        assert not any(await gather(*(opens(student, page) for page in range(100, 220))))


async def test_a_crowd_on_an_empty_day_opens_no_more_than_the_day_has(redis: Redis, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(settings, "LIBRARY_PAGES_A_DAY", 5)
    student = uuid.uuid4()

    assert sum(await gather(*(opens(student, page) for page in range(50)))) == 5


async def test_a_class_signs_in_in_the_same_second(a_session_per_request: AsyncClient, db_session: AsyncSession, redis: Redis):
    """From the one address of a school, each with the right password."""
    hashed = await get_password_hash_async(PASSWORD)
    names = [f"pupil_{number}" for number in range(30)]
    db_session.add_all(User(name="Pupil", username=name, email=f"{name}@example.com", hashed_password=hashed) for name in names)
    await db_session.commit()

    answers = await gather(*(Browser(a_session_per_request).sign_in(name) for name in names))

    assert [answer.status_code for answer in answers] == [200] * 30


async def test_thirty_right_passwords_at_once_are_all_counted(redis: Redis):
    async def signs_in(pupil: str) -> bool:
        asked, _, _ = await lockout().check_and_record("198.51.100.9", pupil)
        proved, _, _ = await lockout().check_and_record("198.51.100.9", pupil, success=True)

        return asked and proved

    answers = await gather(*(signs_in(f"pupil_{number}") for number in range(30)))

    assert all(answers)


async def test_a_known_device_gets_in_while_a_stranger_floods_the_door(redis: Redis):
    async with junk_sign_ins(40):
        mark = known_device.set("a mark")
        answers = [await lockout().check_and_record("198.18.0.7", "salma_11", step % 2 == 1) for step in range(80)]
        known_device.reset(mark)

    assert all(allowed for allowed, _, _ in answers)


async def test_a_page_stays_closed_when_the_limiter_is_gone(redis: Redis, monkeypatch: pytest.MonkeyPatch):
    with socket.socket() as nobody:
        nobody.bind(("127.0.0.1", 0))
        gone = make_redis_client("127.0.0.1", nobody.getsockname()[1], 0, None, CONNECTIONS, 1)
        monkeypatch.setattr(auth.runtime, "rate_limiter", redis_rate_limiter(client=gone))

        with pytest.raises(PagesNotCountedError):
            await count_page(uuid.uuid4(), "BOOK", 1)
        await gone.aclose()


async def test_a_connection_that_fails_gives_its_place_back(server: int):
    with socket.socket() as nobody:
        nobody.bind(("127.0.0.1", 0))
        client = make_redis_client("127.0.0.1", nobody.getsockname()[1], 0, None, 2, 1)
        for _ in range(5):
            with pytest.raises(RedisConnectionError, match="onnect"):
                await client.ping()
        places = client.connection_pool._places

        assert places._value == 2
        await client.aclose()
