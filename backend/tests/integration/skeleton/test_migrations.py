"""The committed migrations build an empty database, and undo it."""

import os
import subprocess
import sys
from collections.abc import AsyncIterator
from pathlib import Path
from uuid import uuid4

import pytest
from sqlalchemy import make_url, text
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool

from src.infrastructure.database.schemas import MODULE_SCHEMAS

BACKEND = Path(__file__).resolve().parents[3]
SCHEMAS = r"SELECT nspname FROM pg_namespace WHERE nspname ~ '^s\d\d_' ORDER BY nspname"


@pytest.fixture
async def empty_database(test_db_url: str) -> AsyncIterator[str]:
    name = f"platform_migrations_{uuid4().hex[:12]}"
    server = create_async_engine(test_db_url, isolation_level="AUTOCOMMIT", poolclass=NullPool)
    async with server.connect() as connection:
        await connection.execute(text(f'CREATE DATABASE "{name}"'))

    yield make_url(test_db_url).set(database=name).render_as_string(hide_password=False)

    async with server.connect() as connection:
        await connection.execute(text(f'DROP DATABASE "{name}" WITH (FORCE)'))
    await server.dispose()


def _alembic(url: str, *arguments: str) -> None:
    done = subprocess.run(
        [sys.executable, "-m", "alembic", *arguments],
        cwd=BACKEND,
        env={**os.environ, "DATABASE_URL": url},
        capture_output=True,
        text=True,
    )
    assert done.returncode == 0, done.stdout + done.stderr


async def _schemas(url: str) -> list[str]:
    engine = create_async_engine(url, poolclass=NullPool)
    async with engine.connect() as connection:
        found = list((await connection.execute(text(SCHEMAS))).scalars())
    await engine.dispose()

    return found


async def test_up_down_and_up_again(empty_database: str):
    _alembic(empty_database, "upgrade", "head")
    assert await _schemas(empty_database) == list(MODULE_SCHEMAS)

    _alembic(empty_database, "downgrade", "base")
    assert await _schemas(empty_database) == []

    _alembic(empty_database, "upgrade", "head")
    _alembic(empty_database, "check")
