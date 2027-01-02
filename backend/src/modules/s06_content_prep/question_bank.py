"""The platform's own questions: every version of each, kept as the generator wrote it (D72, D172).

S06 owns what a question says and where it stands. Whether a student may see it is S07's to say, and nothing here is
served to anyone: ask ``s07_quality.question_gate``.
"""

import hashlib
import json
import uuid
from collections.abc import Collection
from dataclasses import fields
from datetime import UTC, datetime
from typing import Any, Literal

from sqlalchemy import ColumnElement, cast, func, or_, select, tuple_, update
from sqlalchemy.dialects.postgresql import JSONB, array, insert
from sqlalchemy.ext.asyncio import AsyncSession

from ..common.events import record_event
from .ledger import LEDGER
from .models import GeneratedQuestion, GeneratedQuestionVersion, GenerationRun
from .question_content import WITHHELD, Candidate, Placed, ProtectedPlace, QuestionContent, Stored

CANDIDATE_READY = "CandidateReady"
"""A version of a question waits for S07 (D200)."""

Key = tuple[str, int]
"""A question and one version of it."""

_PLACED = tuple(getattr(GeneratedQuestionVersion, field.name) for field in fields(Placed))


async def open_run(db: AsyncSession, run_id: uuid.UUID, name: str, file_hash: str) -> None:
    """Name the file whose questions follow, in the caller's transaction."""
    db.add(GenerationRun(id=run_id, name=name, file_hash=file_hash))
    await db.flush()


def _values(candidate: Candidate) -> dict[str, Any]:
    values = {name: value for name, value in vars(candidate).items() if name not in ("question_id", "activity_page")}
    values["activity_id"] = candidate.activity_id
    values["content"] = candidate.content and candidate.content.model_dump(mode="json")
    values["protected_place"] = candidate.protected_place and candidate.protected_place.model_dump(mode="json")

    return values


def _hash(values: dict[str, Any]) -> str:
    """Of what the question is. What was repaired is a remark on it, and no change of its own."""
    said = {name: value for name, value in values.items() if name != "repair"}

    return hashlib.sha256(json.dumps(said, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def hash_of(candidate: Candidate) -> str:
    return _hash(_values(candidate))


async def store_candidate(
    db: AsyncSession, run_id: uuid.UUID, candidate: Candidate, *, forget_earlier: bool = True
) -> tuple[int, Literal["added", "new_version", "unchanged"]]:
    """Keep the question in the caller's transaction, and answer which version of it this is.

    One that says what any earlier version said is that version: an old file loaded late takes nothing back. A candidate
    without content held words of a verse or a hadith: the versions before lose theirs too, unless it is only suspected
    (``forget_earlier``). Words that were taken out and are now found to be none come back with the file that says them.
    """
    values = _values(candidate)
    content_hash = _hash(values)
    known = await db.execute(
        select(GeneratedQuestionVersion.version, GeneratedQuestionVersion.content_hash)
        .where(GeneratedQuestionVersion.question_id == candidate.question_id)
        .order_by(GeneratedQuestionVersion.version)
    )
    versions = {row.content_hash: row.version for row in known}
    if candidate.content is None and candidate.protected_place is not None and forget_earlier:
        await forget_words(db, candidate.question_id, candidate.protected_place)
    if content_hash in versions:
        if candidate.content is not None:
            await _bring_back(db, candidate.question_id, versions[content_hash], values)
        if candidate.repair is None:
            await _forget_repair(db, candidate.question_id, versions[content_hash])
        return versions[content_hash], "unchanged"

    version = max(versions.values(), default=0) + 1
    written = insert(GeneratedQuestion).values(id=candidate.question_id, latest_version=version, created_at=datetime.now(UTC))
    await db.execute(written.on_conflict_do_update(index_elements=["id"], set_={"latest_version": version}))
    db.add(
        GeneratedQuestionVersion(
            question_id=candidate.question_id, version=version, run_id=run_id, content_hash=content_hash, **values
        )
    )
    await db.flush()
    await record_event(db, LEDGER, CANDIDATE_READY, record_id=candidate.question_id, record_version=version)

    return version, "added" if version == 1 else "new_version"


async def forget_words(db: AsyncSession, question_id: str, place: ProtectedPlace) -> None:
    """A verse or a hadith was found in the question after it was stored: the versions before lose their words too (D258)."""
    row = GeneratedQuestionVersion
    await db.execute(
        update(row)
        .where(row.question_id == question_id, row.content.is_not(None))
        .values(
            content=None,
            repair=None,
            skill=WITHHELD,
            protected_place=func.coalesce(row.protected_place, cast(place.model_dump(mode="json"), JSONB)),
        )
    )


async def _forget_repair(db: AsyncSession, question_id: str, version: int) -> None:
    """The remark on what was repaired may hold the very words that were repaired away."""
    row = GeneratedQuestionVersion
    await db.execute(
        update(row).where(row.question_id == question_id, row.version == version, row.repair.is_not(None)).values(repair=None)
    )


async def _bring_back(db: AsyncSession, question_id: str, version: int, values: dict[str, Any]) -> None:
    row = GeneratedQuestionVersion
    await db.execute(
        update(row)
        .where(row.question_id == question_id, row.version == version, row.content.is_(None))
        .values({name: values[name] for name in ("content", "repair", "skill", "protected_place")})
    )


async def versions_saying(db: AsyncSession, candidates: Collection[Candidate]) -> dict[str, int]:
    """The version that already says what each of these does, for those that have one."""
    hashes = {(candidate.question_id, hash_of(candidate)) for candidate in candidates}
    row = GeneratedQuestionVersion
    found = await db.execute(select(row.question_id, row.version).where(tuple_(row.question_id, row.content_hash).in_(hashes)))

    return dict(found.tuples().all())


async def _placed(db: AsyncSession, *where: ColumnElement[bool]) -> list[Placed]:
    found = await db.execute(select(*_PLACED).where(*where))

    return sorted((Placed(*row) for row in found), key=lambda one: one.order)


async def placed_in_lesson(db: AsyncSession, book_id: str, first_page: int) -> list[Placed]:
    """Every version that stands in this lesson, in the order of D66."""
    return await _placed(
        db, GeneratedQuestionVersion.book_id == book_id, GeneratedQuestionVersion.lesson_first_page == first_page
    )


async def placed_like(db: AsyncSession, one: Placed) -> list[Placed]:
    """Versions of other questions of the book on the same place of the reference bank, or on the same skill.

    None from a later lesson: a student is not given an idea they have not reached (D86).
    """
    alike = [GeneratedQuestionVersion.skill == one.skill]
    if one.pattern_ids:
        alike.append(cast(GeneratedQuestionVersion.pattern_ids, JSONB).has_any(array(one.pattern_ids)))

    return await _placed(
        db,
        GeneratedQuestionVersion.book_id == one.book_id,
        GeneratedQuestionVersion.lesson_first_page <= one.lesson_first_page,
        GeneratedQuestionVersion.question_id != one.question_id,
        or_(*alike),
    )


async def placed_of(db: AsyncSession, question_ids: Collection[str] | None = None) -> list[Placed]:
    """Every version of these questions, or of all."""
    return await _placed(db, *([] if question_ids is None else [GeneratedQuestionVersion.question_id.in_(question_ids)]))


async def read_versions(db: AsyncSession, keys: Collection[Key]) -> dict[Key, Stored]:
    """What these versions say. For S07, which decides who may read it."""
    if not keys:
        return {}
    row = GeneratedQuestionVersion
    found = await db.scalars(select(row).where(tuple_(row.question_id, row.version).in_(keys)))

    return {(one.question_id, one.version): _stored(one) for one in found}


def _stored(row: GeneratedQuestionVersion) -> Stored:
    return Stored(
        placed=Placed(*(getattr(row, field.name) for field in fields(Placed))),
        pages=row.pages,
        content=QuestionContent.model_validate(row.content) if row.content is not None else None,
        protected_place=ProtectedPlace.model_validate(row.protected_place) if row.protected_place is not None else None,
    )


async def run_names(db: AsyncSession, run_ids: Collection[uuid.UUID]) -> dict[uuid.UUID, str]:
    found = await db.execute(select(GenerationRun.id, GenerationRun.name).where(GenerationRun.id.in_(run_ids)))

    return {row.id: row.name for row in found}
