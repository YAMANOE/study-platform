import os

# Configure the environment BEFORE importing anything from ``src``: the crudauth
# ``auth`` singleton is constructed at import time and reads the session and rate
# limiter backends, so both must be in-memory (no Redis) before that import runs.
os.environ.setdefault("SESSION_BACKEND", "memory")
os.environ.setdefault("RATE_LIMITER_BACKEND", "memory")
os.environ.setdefault("OAUTH_GOOGLE_CLIENT_ID", "test-google-client-id")
os.environ.setdefault("OAUTH_GOOGLE_CLIENT_SECRET", "test-google-client-secret")
os.environ.setdefault("OAUTH_GITHUB_CLIENT_ID", "test-github-client-id")
os.environ.setdefault("OAUTH_GITHUB_CLIENT_SECRET", "test-github-client-secret")
# Tests run over http (base_url http://test), so the session/CSRF cookies must not be
# Secure-only or httpx won't send them back on follow-up requests.
os.environ.setdefault("SESSION_SECURE_COOKIES", "false")
os.environ.setdefault("SECRET_KEY", "test_secret_key_for_tests_with_32_bytes_at_least")
# The app's own clients must reach no real server: one on this machine would answer, and a
# connection kept from one test's event loop then fails to close in another's. The tests that
# need a database use ``test_db_url``.
for port in ("POSTGRES_PORT", "CACHE_REDIS_PORT", "RATE_LIMITER_REDIS_PORT", "TASKIQ_REDIS_PORT"):
    os.environ.setdefault(port, "1")
os.environ.setdefault("ADMIN_ENABLED", "true")
os.environ.setdefault("ADMIN_USERNAME", "admin")
os.environ.setdefault("ADMIN_PASSWORD", "s3cret")
os.environ.setdefault("SQLITE_URI", ":memory:")
os.environ.setdefault("SQLITE_ASYNC_PREFIX", "sqlite+aiosqlite:///")

# Disable the testcontainers Ryuk reaper. Under `pytest -n auto`, each xdist worker
# is a separate process that spins up its own Ryuk container, and Docker Desktop
# chokes mapping all their ports at once ("Port mapping ... port 8080 is not
# available"). Testcontainers' own `with` blocks still clean up on normal exit.
os.environ.setdefault("TESTCONTAINERS_RYUK_DISABLED", "true")

import asyncio  # noqa: E402
import sys  # noqa: E402
import uuid  # noqa: E402
from collections.abc import Iterator  # noqa: E402
from pathlib import Path  # noqa: E402

import pytest  # noqa: E402
import pytest_asyncio  # noqa: E402
import redis as syncredis  # noqa: E402
import redis.asyncio as aioredis  # noqa: E402
from httpx import ASGITransport, AsyncClient  # noqa: E402
from sqlalchemy import URL, make_url, text  # noqa: E402
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402
from sqlalchemy.pool import NullPool  # noqa: E402
from testcontainers.core.docker_client import DockerClient  # noqa: E402
from testcontainers.postgres import PostgresContainer  # noqa: E402

from src.infrastructure.config.settings import get_settings  # noqa: E402
from src.infrastructure.database.session import Base, async_session, build_engine  # noqa: E402
from src.infrastructure.handover import drain  # noqa: E402
from src.interfaces.main import app  # noqa: E402
from src.modules.s01_identity.contact import senders  # noqa: E402
from tests.wiring import PYTEST_PLUGINS  # noqa: E402

TEST_DATABASE_URL = get_settings().DATABASE_URL

backend_dir = Path(__file__).parent.parent
sys.path.append(str(backend_dir))


pytest_plugins = PYTEST_PLUGINS


POSTGRES_IMAGE = "postgres:16-alpine"


def is_docker_running() -> bool:
    try:
        DockerClient()
        return True
    except Exception:
        return False


TEST_POSTGRES_URL_VARIABLE = "TEST_POSTGRES_URL"
"""Names a running PostgreSQL server to test against, instead of a container.

The value is a server, such as ``postgresql://postgres:postgres@127.0.0.1:5432``. The suite creates
a database of its own there and drops it at the end; it never touches one that already exists.
"""


async def _on_the_server(server: URL, statement: str) -> None:
    """Run one statement outside a transaction, on the server's maintenance database."""
    engine = create_async_engine(server.set(database="postgres"), isolation_level="AUTOCOMMIT", poolclass=NullPool)
    async with engine.connect() as connection:
        await connection.execute(text(statement))
    await engine.dispose()


@pytest.fixture(scope="session")
def pg_url() -> Iterator[str]:
    """The asyncpg URL of a database the suite owns: on the named server, else in a container."""
    named = os.environ.get(TEST_POSTGRES_URL_VARIABLE)
    if named:
        server = make_url(named).set(drivername="postgresql+asyncpg")
        database = f"platform_test_{uuid.uuid4().hex[:12]}"
        asyncio.run(_on_the_server(server, f'CREATE DATABASE "{database}"'))
        try:
            yield server.set(database=database).render_as_string(hide_password=False)
        finally:
            asyncio.run(_on_the_server(server, f'DROP DATABASE "{database}" WITH (FORCE)'))
        return

    if not is_docker_running():
        pytest.skip(f"Docker is required, or a server named in {TEST_POSTGRES_URL_VARIABLE}")

    with PostgresContainer(POSTGRES_IMAGE) as pg:
        yield pg.get_connection_url(driver="asyncpg")


@pytest.fixture
def test_db_url(pg_url: str) -> str:
    """The URL of the test database."""
    return pg_url


@pytest_asyncio.fixture(scope="function")
async def test_db_engine(test_db_url, monkeypatch):
    """Create a SQLAlchemy engine for testing. The development sender of codes writes there too."""
    engine = build_engine(test_db_url)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    monkeypatch.setattr(senders, "open_session", async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False))
    yield engine
    await drain()
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    await engine.dispose()


@pytest_asyncio.fixture(scope="function")
async def test_db(test_db_engine):
    """Create a test database session."""
    test_session = sessionmaker(test_db_engine, class_=AsyncSession, expire_on_commit=False)
    async with test_session() as session:  # type: ignore
        yield session


@pytest_asyncio.fixture(scope="function")
async def db_session(test_db):
    """Alias for test_db."""
    yield test_db


@pytest_asyncio.fixture(scope="function")
async def client(test_db):
    """Create a test client with an overridden database session."""
    app.dependency_overrides = {}

    async def override_get_db():
        yield test_db

    app.dependency_overrides[async_session] = override_get_db

    os.environ["POSTGRES_SERVER"] = "localhost"

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        yield ac

    app.dependency_overrides = {}


@pytest_asyncio.fixture(scope="function")
async def a_session_per_request(test_db_engine):
    """A client whose requests each get their own session, so they can run at once."""
    sessions = async_sessionmaker(test_db_engine, class_=AsyncSession, expire_on_commit=False)

    async def one_session():
        async with sessions() as session:
            yield session

    app.dependency_overrides[async_session] = one_session
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as racing:
        yield racing

    app.dependency_overrides = {}


@pytest.fixture(autouse=True)
def patch_redis_pipeline_for_tests(monkeypatch):
    """Patch Redis pipeline so tests don't need a live Redis."""

    class MockPipeline:
        def __init__(self, *args, **kwargs):
            self.commands = []

        def execute(self, *args, **kwargs):
            return [True for _ in self.commands]

        async def aexecute(self, *args, **kwargs):
            return [True for _ in self.commands]

        def set(self, *args, **kwargs):
            self.commands.append(("set", args, kwargs))
            return self

        def sadd(self, *args, **kwargs):
            self.commands.append(("sadd", args, kwargs))
            return self

        def srem(self, *args, **kwargs):
            self.commands.append(("srem", args, kwargs))
            return self

        def expire(self, *args, **kwargs):
            self.commands.append(("expire", args, kwargs))
            return self

        def delete(self, *args, **kwargs):
            self.commands.append(("delete", args, kwargs))
            return self

    monkeypatch.setattr(aioredis.Redis, "pipeline", MockPipeline)
    monkeypatch.setattr(syncredis.Redis, "pipeline", MockPipeline)
