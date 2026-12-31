"""The committed migrations build an empty database, and undo it."""

import os
import re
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


async def test_students_from_before_the_watermark_code_each_get_one(empty_database: str):
    _alembic(empty_database, "upgrade", "0002")
    engine = create_async_engine(empty_database, poolclass=NullPool)
    async with engine.begin() as connection:
        for number in (1, 2, 3):
            account = await connection.scalar(
                text(
                    "INSERT INTO s01_identity.user (name, username, hashed_password, profile_image_url, is_superuser, "
                    "email_verified, token_version, created_at, is_deleted) "
                    "VALUES ('n', :name, 'x', '', false, false, 0, now(), false) RETURNING id"
                ),
                {"name": f"student_{number}"},
            )
            await connection.execute(
                text(
                    "INSERT INTO s01_identity.student (id, account_id, grade, version, created_at) "
                    "VALUES (gen_random_uuid(), :account, 11, 1, now())"
                ),
                {"account": account},
            )

    _alembic(empty_database, "upgrade", "head")

    async with engine.connect() as connection:
        codes = list((await connection.execute(text("SELECT watermark_code FROM s01_identity.student"))).scalars())
    await engine.dispose()
    assert len(set(codes)) == 3
    assert all(re.fullmatch(r"ط-[0-9]{7}", code) for code in codes)


async def test_the_first_answers_from_before_0019_get_their_day_from_their_events(empty_database: str):
    _alembic(empty_database, "upgrade", "0018")
    engine = create_async_engine(empty_database, poolclass=NullPool)
    answered, unanswered, without_event = uuid4(), uuid4(), uuid4()
    async with engine.begin() as connection:
        for attempt, option in ((answered, "a"), (unanswered, None), (without_event, "a")):
            await connection.execute(
                text(
                    "INSERT INTO s08_practice.bank_attempt (id, student_id, question_id, question_version, activity_id, "
                    "book_id, lesson_first_page, asked_as, given_at, touched_at, tries, first_option, first_correct, "
                    "first_with_hints, last_option, version) VALUES (:id, gen_random_uuid(), 'q', 1, 'B/p001/q', 'B', 1, "
                    "'practice', now(), now(), :tries, :option, :correct, 0, :option, 1)"
                ),
                {"id": attempt, "tries": int(option is not None), "option": option, "correct": False if option else None},
            )
        for attempt, kind, day in (
            (answered, "PracticeScored", 3),
            (answered, "PracticeScored", 2),
            (answered, "HelpOpened", 1),
        ):
            await connection.execute(
                text(
                    "INSERT INTO s08_practice.outbox_event (event_id, event_type, contract_version, record_id, "
                    "record_version, occurred_at, trace_id) VALUES (gen_random_uuid(), :kind, 1, :record, 1, "
                    "make_timestamptz(2026, 12, :day, 0, 0, 0, 'UTC'), 't')"
                ),
                {"kind": kind, "record": str(attempt), "day": day},
            )

    _alembic(empty_database, "upgrade", "head")

    async with engine.connect() as connection:
        found = await connection.execute(text("SELECT id, first_answered_at FROM s08_practice.bank_attempt"))
        days = {row.id: row.first_answered_at and row.first_answered_at.isoformat()[:10] for row in found}
    await engine.dispose()
    assert days == {answered: "2026-12-02", unanswered: None, without_event: None}
