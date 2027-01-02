"""The ideas of each lesson, and which one each question is about (D86, D140).

One agent groups a lesson's questions into ideas inside the frame of the book's headings. A second one, which saw the
ideas and the questions but not the grouping, places each question again. A question the two place differently stays
without an idea: it is practised, and proves nothing. Under ``MIN_AGREEMENT`` the lesson is not taken at all.
"""

import hashlib
import json
import random
import re
from collections import Counter
from collections.abc import Collection
from dataclasses import dataclass, field
from pathlib import Path
from typing import Annotated, Any, Self, TypeVar

from pydantic import ConfigDict, Field, ValidationError, model_validator
from sqlalchemy import delete, func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from ..common.schemas import EncodableText
from ..s05_library.constants import BOOK_ID_MAX_LENGTH
from ..s05_library.exceptions import BookNotFoundError, LessonNotFoundError
from ..s05_library.schemas import LessonRead
from ..s05_library.service import require_lesson
from .models import GeneratedQuestion, GeneratedQuestionVersion, Idea, QuestionIdea
from .question_content import IDEA_ID_MAX_LENGTH, IDEA_NAME_MAX_LENGTH, QUESTION_ID_PATTERN

MIN_AGREEMENT = 0.9
"""Of a lesson's questions, how many the two agents put under the same idea."""
NUMBER_IN_LESSON = re.compile(r"i[1-9]\d?")


class IdeaFileError(Exception):
    """The files cannot be used. Nothing was changed."""


class _Part(EncodableText):
    model_config = ConfigDict(extra="forbid")


IdeaId = Annotated[str, Field(min_length=1, max_length=IDEA_ID_MAX_LENGTH)]


class GivenIdea(_Part):
    id: IdeaId
    name: Annotated[str, Field(min_length=1, max_length=IDEA_NAME_MAX_LENGTH)]
    covers: Annotated[str, Field(min_length=1, max_length=600)]
    pages: Annotated[list[int], Field(min_length=1)]
    merged_into: IdeaId | None = None


class PlacedQuestion(_Part):
    id: Annotated[str, Field(pattern=QUESTION_ID_PATTERN)]
    idea: IdeaId | None
    """Null when none fits."""
    also: list[IdeaId] = []


class PlacedLesson(_Part):
    """What the second agent writes."""

    book_id: Annotated[str, Field(min_length=1, max_length=BOOK_ID_MAX_LENGTH)]
    lesson_first_page: Annotated[int, Field(ge=1)]
    questions: Annotated[list[PlacedQuestion], Field(min_length=1)]

    @model_validator(mode="after")
    def _places_each_question_once(self) -> Self:
        if len({one.id for one in self.questions}) != len(self.questions):
            raise ValueError("a question is there twice")
        for one in self.questions:
            if len({one.idea, *one.also}) != 1 + len(one.also) or (one.idea is None and one.also):
                raise ValueError(f"{one.id}: an idea is there twice, or others stand beside no main one")

        return self


class GroupedLesson(PlacedLesson):
    """What the first agent writes: the ideas in the order of the book, and where it puts each question."""

    ideas: Annotated[list[GivenIdea], Field(min_length=1)]

    @model_validator(mode="after")
    def _names_each_idea_once(self) -> Self:
        prefix = f"{self.book_id}/p{self.lesson_first_page:03d}/"
        for one in self.ideas:
            if not one.id.startswith(prefix) or not NUMBER_IN_LESSON.fullmatch(one.id.removeprefix(prefix)):
                raise ValueError(f"{one.id}: an idea of this lesson is named {prefix}i1, {prefix}i2 and so on")
        if len({one.id for one in self.ideas}) != len(self.ideas):
            raise ValueError("an idea is there twice")
        if len({one.name.strip() for one in self.open_ideas}) != len(self.open_ideas):
            raise ValueError("two ideas have one name")
        known = {one.id for one in self.open_ideas}
        if astray := [one.id for one in self.ideas if one.merged_into is not None and one.merged_into not in known]:
            raise ValueError(f"{astray}: joined to an idea that is not open in this file")

        return self

    @property
    def open_ideas(self) -> list[GivenIdea]:
        return [one for one in self.ideas if one.merged_into is None]


@dataclass
class Compared:
    """How far the two agents agree. A question that both leave without an idea is not agreement on one."""

    questions: int
    agreed: dict[str, list[str]] = field(default_factory=dict)
    """The idea of each, and after it those that both name beside it."""
    differ: list[tuple[str, str | None, str | None]] = field(default_factory=list)
    """Each question with the first agent's idea and the second's."""

    @property
    def agreement(self) -> float:
        return len(self.agreed) / self.questions

    @property
    def passed(self) -> bool:
        return self.agreement >= MIN_AGREEMENT

    @property
    def per_idea(self) -> Counter[str]:
        return Counter(ideas[0] for ideas in self.agreed.values())


File = TypeVar("File", bound=PlacedLesson)


def compare(grouped: GroupedLesson, placed: PlacedLesson) -> Compared:
    """Raises ``IdeaFileError`` when the two files are not about the same questions and the same ideas."""
    if (grouped.book_id, grouped.lesson_first_page) != (placed.book_id, placed.lesson_first_page):
        raise IdeaFileError("the two files are about two lessons")
    first, second = ({one.id: one for one in lesson.questions} for lesson in (grouped, placed))
    if astray := first.keys() ^ second.keys():
        raise IdeaFileError(f"in one file alone: {sorted(astray)}")
    known = {one.id for one in grouped.open_ideas}
    for one in (*grouped.questions, *placed.questions):
        if unknown := [idea for idea in (one.idea, *one.also) if idea is not None and idea not in known]:
            raise IdeaFileError(f"{one.id}: no open idea {unknown}")

    found = Compared(questions=len(first))
    for question_id, one in sorted(first.items()):
        other = second[question_id]
        if one.idea is not None and one.idea == other.idea:
            found.agreed[question_id] = [one.idea, *(idea for idea in one.also if idea in other.also)]
        else:
            found.differ.append((question_id, one.idea, other.idea))

    return found


def _read(path: Path, kind: type[File]) -> tuple[File, bytes]:
    try:
        written = path.read_bytes()
        return kind.model_validate_json(written), written
    except (OSError, ValidationError) as error:
        raise IdeaFileError(f"{path}: {error}") from error


def read_grouped(path: Path) -> GroupedLesson:
    return _read(path, GroupedLesson)[0]


def read_placed(path: Path) -> PlacedLesson:
    return _read(path, PlacedLesson)[0]


async def _latest(db: AsyncSession, book_id: str, first_page: int) -> list[GeneratedQuestionVersion]:
    """The newest version of each question of the lesson that has words, in the order of D66."""
    row = GeneratedQuestionVersion
    found = await db.scalars(
        select(row)
        .join(GeneratedQuestion, (GeneratedQuestion.id == row.question_id) & (GeneratedQuestion.latest_version == row.version))
        .where(row.book_id == book_id, row.lesson_first_page == first_page, row.content.is_not(None))
        .order_by(row.path, row.position, row.question_id)
    )

    return list(found)


async def questions_to_group(db: AsyncSession, book_id: str, first_page: int) -> dict[str, Any]:
    """What the first agent is given beside the pages of the book."""
    lesson = await _lesson(db, book_id, first_page)

    return {
        "book_id": book_id,
        "lesson_first_page": first_page,
        "lesson_last_page": lesson.last_page,
        "lesson_name": lesson.lesson_name,
        "questions": [
            {
                "id": one.question_id,
                "skill": one.skill,
                "pages": one.pages,
                **one.content,
                "figure": _said_of(one.content["figure"]),
            }
            for one in await _latest(db, book_id, first_page)
            if one.content is not None
        ],
    }


async def questions_to_place(db: AsyncSession, grouped: GroupedLesson) -> dict[str, Any]:
    """What the second agent is given, and all of it: no grouping, no ``skill``, and another order.

    The hints stay out with the ``skill``, whose words some of them print, and the sheets, which would place by themselves.
    """
    questions = [
        {
            "id": one.question_id,
            "stem": one.content["stem"],
            "passage": one.content["passage"],
            "figure": _said_of(one.content["figure"]),
            "options": [{"id": option["id"], "text": option["text"]} for option in one.content["options"]],
        }
        for one in await _latest(db, grouped.book_id, grouped.lesson_first_page)
        if one.content is not None
    ]
    random.Random(f"{grouped.book_id}/{grouped.lesson_first_page}").shuffle(questions)  # noqa: S311

    return {
        "book_id": grouped.book_id,
        "lesson_first_page": grouped.lesson_first_page,
        "ideas": [one.model_dump(include={"id", "name", "covers"}) for one in grouped.open_ideas],
        "questions": questions,
    }


def _said_of(figure: dict[str, Any] | None) -> str | None:
    """A drawing in words: its code tells an agent nothing."""
    return figure["description"] if figure else None


async def _lesson(db: AsyncSession, book_id: str, first_page: int) -> LessonRead:
    try:
        return await require_lesson(db, book_id, first_page)
    except (BookNotFoundError, LessonNotFoundError) as error:
        raise IdeaFileError(str(error)) from error


async def load(db: AsyncSession, grouped_file: Path, placed_file: Path) -> Compared:
    """Keep the lesson's ideas, and the idea of each question the two agents agree on. The same files change nothing.

    The ideas are proposed until ``confirm``. Loading a lesson again replaces where its questions stand, and confirmed
    ideas that say what they said stay confirmed.

    Raises:
        IdeaFileError: The files break a rule, or the two agents agree on too little. Nothing was changed.
    """
    (grouped, one), (placed, other) = _read(grouped_file, GroupedLesson), _read(placed_file, PlacedLesson)
    files_hash = hashlib.sha256(hashlib.sha256(one).digest() + hashlib.sha256(other).digest()).hexdigest()
    found = compare(grouped, placed)
    if not found.passed:
        raise IdeaFileError(f"the two agents agree on {len(found.agreed)} of {found.questions}: under {MIN_AGREEMENT:.0%}")

    await db.execute(select(func.pg_advisory_xact_lock(func.hashtext("s06_content_prep.ideas"))))
    await _check_against_library(db, grouped)
    await _store_ideas(db, grouped)
    await db.execute(delete(QuestionIdea).where(QuestionIdea.question_id.in_([one.id for one in grouped.questions])))
    await db.execute(
        insert(QuestionIdea),
        [
            {"question_id": question_id, "idea_id": idea_id, "main": at == 0, "files_hash": files_hash}
            for question_id, ideas in found.agreed.items()
            for at, idea_id in enumerate(ideas)
        ],
    )
    await db.commit()

    return found


async def _check_against_library(db: AsyncSession, grouped: GroupedLesson) -> None:
    book_id, first_page = grouped.book_id, grouped.lesson_first_page
    lesson = await _lesson(db, book_id, first_page)
    for one in grouped.ideas:
        if outside := [page for page in one.pages if not first_page <= page <= lesson.last_page]:
            raise IdeaFileError(f"{one.id}: sheets {outside} are not of this lesson")
    stored = {one.question_id for one in await _latest(db, book_id, first_page)}
    if astray := stored ^ {one.id for one in grouped.questions}:
        raise IdeaFileError(f"not a question of this lesson, or left out of the files: {sorted(astray)}")


async def _store_ideas(db: AsyncSession, grouped: GroupedLesson) -> None:
    where = (Idea.book_id == grouped.book_id, Idea.lesson_first_page == grouped.lesson_first_page)
    stored = {one.id: one for one in await db.scalars(select(Idea).where(*where))}
    if gone := stored.keys() - {one.id for one in grouped.ideas}:
        raise IdeaFileError(f"{sorted(gone)}: an idea is not taken away. Join it to another with merged_into")

    # Those that others are joined to go first.
    for position, one in sorted(enumerate(grouped.ideas, 1), key=lambda placed: placed[1].merged_into is not None):
        row = stored.get(one.id)
        if row is None:
            row = Idea(
                id=one.id,
                book_id=grouped.book_id,
                lesson_first_page=grouped.lesson_first_page,
                position=position,
                name=one.name,
                covers=one.covers,
                pages=one.pages,
                state="proposed",
                merged_into=one.merged_into,
            )
            db.add(row)
        elif (row.name, row.covers, row.pages, row.merged_into) != (one.name, one.covers, one.pages, one.merged_into):
            row.name, row.covers, row.pages, row.merged_into = one.name, one.covers, one.pages, one.merged_into
            row.state = "proposed"
        row.position = position
        await db.flush()


async def confirm(db: AsyncSession, book_id: str, first_page: int) -> int:
    """Someone read the lesson's list and accepts it. Answers how many ideas were waiting."""
    found = await db.execute(
        update(Idea)
        .where(Idea.book_id == book_id, Idea.lesson_first_page == first_page, Idea.state == "proposed")
        .values(state="confirmed")
        .returning(Idea.id)
    )
    confirmed = len(found.all())
    await db.commit()

    return confirmed


async def registered_among(db: AsyncSession, idea_ids: Collection[str]) -> set[str]:
    """Those of them that are ideas of a confirmed list, and not joined to another."""
    found = await db.scalars(
        select(Idea.id).where(Idea.id.in_(idea_ids), Idea.state == "confirmed", Idea.merged_into.is_(None))
    )

    return set(found)


async def questions_of(db: AsyncSession, idea_ids: Collection[str]) -> dict[str, set[str]]:
    """The questions of which each of these is the main idea. Whether a question may be used is S07's to say."""
    found = await db.execute(
        select(QuestionIdea.idea_id, QuestionIdea.question_id).where(QuestionIdea.idea_id.in_(idea_ids), QuestionIdea.main)
    )
    questions: dict[str, set[str]] = {}
    for idea_id, question_id in found.tuples():
        questions.setdefault(idea_id, set()).add(question_id)

    return questions


def written(content: dict[str, Any]) -> str:
    return json.dumps(content, ensure_ascii=False, indent=1)
