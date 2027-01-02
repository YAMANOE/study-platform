"""Where a student stopped in an explanation, and their MathLab sheet."""

import hashlib
import json
import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import func, select, union_all
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from ..common.events import record_event
from ..common.operations import OperationResult, run_once
from ..s05_library.explanation import start_of_activity
from .activity import Act, record_on
from .constants import (
    SHEET_CLEARED,
    SHEET_CREATED,
    SHEET_MAX_LINE_LENGTH,
    SHEET_MAX_LINES,
    SHEET_MAX_POINTS,
    SHEET_MAX_STROKES,
    SHEET_RESTORED,
)
from .exceptions import (
    NoArchivedSheetError,
    NoPositionError,
    NoRejectedCopyError,
    NoSheetError,
    SheetConflictError,
    SheetLimitError,
    StalePositionError,
)
from .ledger import LEDGER
from .models import ArchivedSheet, ExplanationPosition, RejectedSheetCopy, Sheet
from .schemas import (
    ArchivedSheetList,
    ArchivedSheetRead,
    PositionRead,
    PositionWrite,
    RejectedCopyRead,
    SheetClear,
    SheetContent,
    SheetRead,
    SheetReplaced,
    SheetRestore,
    SheetSaved,
    SheetWrite,
)


async def _where_kept(db: AsyncSession, student_id: uuid.UUID, activity_id: str) -> str:
    """The id this student's work on the activity is kept under.

    An activity that runs over two pages has an id on each, and the library says which one it starts with. An id the
    student already has work under needs no question: every autosave but the first is that case.

    Raises:
        ActivityNotFoundError: The library has no such activity.
    """
    known = union_all(
        *(
            select(table.activity_id).where(table.student_id == student_id, table.activity_id == activity_id)
            for table in (Sheet, ExplanationPosition)
        )
    ).limit(1)
    if await db.scalar(known) is not None:
        return activity_id

    return await start_of_activity(db, activity_id)


async def read_position(db: AsyncSession, student_id: uuid.UUID, activity_id: str) -> PositionRead:
    """The last confirmed position, in the newest version of the explanation the student has one in.

    Raises:
        ActivityNotFoundError: The library has no such activity.
        NoPositionError: Nothing is stored.
    """
    stored = await _position(db, student_id, await _where_kept(db, student_id, activity_id))
    if stored is None:
        raise NoPositionError(f"no position on {activity_id}")

    return stored


async def _position(
    db: AsyncSession, student_id: uuid.UUID, activity_id: str, version: int | None = None
) -> PositionRead | None:
    wanted = select(ExplanationPosition).where(
        ExplanationPosition.student_id == student_id, ExplanationPosition.activity_id == activity_id
    )
    if version is not None:
        wanted = wanted.where(ExplanationPosition.explanation_version == version)
    row = await db.scalar(
        wanted.order_by(ExplanationPosition.explanation_version.desc()).limit(1).execution_options(populate_existing=True)
    )

    return PositionRead.model_validate(row, from_attributes=True) if row is not None else None


async def save_position(
    db: AsyncSession, student_id: uuid.UUID, operation_id: uuid.UUID, asked: PositionWrite, *, consented: bool
) -> OperationResult:
    """Store the position unless a later one is stored already.

    Raises:
        ActivityNotFoundError: The library has no such activity.
        StalePositionError: ``client_sequence`` is not greater than the stored one.
    """

    async def work() -> PositionRead:
        activity_id = await _where_kept(db, student_id, asked.activity_id)
        now = datetime.now(UTC)
        written = insert(ExplanationPosition).values(
            **asked.model_dump(exclude={"activity_id"}),
            furthest_ms=asked.position_ms,
            student_id=student_id,
            activity_id=activity_id,
            saved_at=now,
        )
        # One statement, so of two writes at once the later sequence stays, whichever arrives first.
        done = await db.execute(
            written.on_conflict_do_update(
                index_elements=["student_id", "activity_id", "explanation_version"],
                set_={
                    **{name: written.excluded[name] for name in ("position_ms", "step_index", "client_sequence", "saved_at")},
                    "furthest_ms": func.greatest(ExplanationPosition.furthest_ms, written.excluded.position_ms),
                },
                where=written.excluded.client_sequence > ExplanationPosition.client_sequence,
            ).returning(ExplanationPosition.client_sequence)
        )
        accepted = done.first() is not None
        stored = await _position(db, student_id, activity_id, asked.explanation_version)
        assert stored is not None
        if not accepted:
            raise StalePositionError(stored)
        await record_on(db, student_id, Act.EXPLANATION_WATCHED, activity_id, now, consented=consented)

        return stored

    return await run_once(
        db,
        LEDGER,
        actor=f"student:{student_id}",
        operation_id=operation_id,
        action="practice.position.save",
        body=asked,
        status_code=200,
        work=work,
    )


async def _sheet(db: AsyncSession, student_id: uuid.UUID, activity_id: str, *, lock: bool = False) -> Sheet | None:
    wanted = select(Sheet).where(Sheet.student_id == student_id, Sheet.activity_id == activity_id)
    if lock:
        wanted = wanted.with_for_update()

    found: Sheet | None = await db.scalar(wanted.execution_options(populate_existing=True))
    return found


def _read(sheet: Sheet) -> SheetRead:
    return SheetRead(activity_id=sheet.activity_id, revision=sheet.revision, saved_at=sheet.saved_at, **sheet.content)


async def read_sheet(db: AsyncSession, student_id: uuid.UUID, activity_id: str) -> SheetRead:
    """The student's sheet on an activity.

    Raises:
        ActivityNotFoundError: The library has no such activity.
        NoSheetError: Nothing is stored.
    """
    sheet = await _sheet(db, student_id, await _where_kept(db, student_id, activity_id))
    if sheet is None:
        raise NoSheetError(f"no sheet on {activity_id}")

    return _read(sheet)


def _refuse_too_much(asked: SheetWrite) -> None:
    for limit, maximum, received in (
        ("strokes", SHEET_MAX_STROKES, len(asked.strokes)),
        ("points", SHEET_MAX_POINTS, sum(len(stroke.points) for stroke in asked.strokes)),
        ("typed_lines", SHEET_MAX_LINES, len(asked.typed)),
        ("typed_line_length", SHEET_MAX_LINE_LENGTH, max(map(len, asked.typed), default=0)),
    ):
        if received > maximum:
            raise SheetLimitError(limit, maximum, received)


def _hash(content: dict[str, Any]) -> str:
    return hashlib.sha256(json.dumps(content, sort_keys=True).encode()).hexdigest()


class _OldRevisionError(Exception):
    """Leaves ``run_once``, which undoes what the operation wrote, before the refused work is stored."""

    def __init__(self, activity_id: str) -> None:
        self.activity_id = activity_id


async def save_sheet(
    db: AsyncSession, student_id: uuid.UUID, operation_id: uuid.UUID, asked: SheetWrite, *, consented: bool
) -> OperationResult:
    """Replace the sheet with this work, if it was built on the stored revision.

    Raises:
        ActivityNotFoundError: The library has no such activity.
        SheetLimitError: The work is more than a sheet holds.
        NoSheetError: ``base_revision`` names a revision and nothing is stored.
        SheetConflictError: The stored sheet is at another revision. The refused work was kept as a copy.
    """
    _refuse_too_much(asked)
    content = SheetContent.model_validate(asked.model_dump(include=set(SheetContent.model_fields))).model_dump(mode="json")

    async def work() -> SheetSaved:
        activity_id = await _where_kept(db, student_id, asked.activity_id)
        sheet = await _sheet(db, student_id, activity_id, lock=True)
        if asked.strokes or asked.typed:
            await record_on(db, student_id, Act.SHEET_SAVED, activity_id, datetime.now(UTC), consented=consented)
        if sheet is None:
            return await _create_sheet(db, student_id, activity_id, asked.base_revision, content)
        if sheet.revision != asked.base_revision:
            raise _OldRevisionError(activity_id)

        sheet.content = content
        sheet.revision += 1
        sheet.saved_at = datetime.now(UTC)
        await db.flush()

        return SheetSaved(revision=sheet.revision, saved_at=sheet.saved_at)

    try:
        return await run_once(
            db,
            LEDGER,
            actor=f"student:{student_id}",
            operation_id=operation_id,
            action="practice.sheet.save",
            body=asked,
            status_code=200,
            work=work,
        )
    except _OldRevisionError as refused:
        raise await _keep_rejected(db, student_id, refused.activity_id, asked.base_revision, content) from refused


async def _create_sheet(
    db: AsyncSession, student_id: uuid.UUID, activity_id: str, base_revision: int, content: dict[str, Any]
) -> SheetSaved:
    if base_revision != 0:
        raise NoSheetError(f"no sheet on {activity_id} to be at revision {base_revision}")

    now = datetime.now(UTC)
    sheet_id = await db.scalar(
        insert(Sheet)
        .values(
            id=uuid.uuid4(),
            student_id=student_id,
            activity_id=activity_id,
            content=content,
            revision=1,
            saved_at=now,
            created_at=now,
        )
        .on_conflict_do_nothing()
        .returning(Sheet.id)
    )
    if sheet_id is None:
        # Another request created it after we looked.
        raise _OldRevisionError(activity_id)

    await record_event(db, LEDGER, SHEET_CREATED, record_id=sheet_id, record_version=1)

    return SheetSaved(revision=1, saved_at=now)


async def _keep_rejected(
    db: AsyncSession, student_id: uuid.UUID, activity_id: str, base_revision: int, content: dict[str, Any]
) -> SheetConflictError:
    """Store the refused work, commit, and make the refusal that shows the stored sheet beside it."""
    sheet = await _sheet(db, student_id, activity_id)
    assert sheet is not None
    content_hash = _hash(content)
    await db.execute(
        insert(RejectedSheetCopy)
        .values(
            id=uuid.uuid4(),
            sheet_id=sheet.id,
            base_revision=base_revision,
            content=content,
            content_hash=content_hash,
            rejected_at=datetime.now(UTC),
        )
        .on_conflict_do_nothing()
    )
    copy_id = await db.scalar(
        select(RejectedSheetCopy.id).where(
            RejectedSheetCopy.sheet_id == sheet.id, RejectedSheetCopy.content_hash == content_hash
        )
    )
    assert copy_id is not None
    stored = _read(sheet)
    await db.commit()

    return SheetConflictError(stored, copy_id)


async def _put_away(db: AsyncSession, sheet: Sheet, now: datetime) -> uuid.UUID | None:
    """Archive what is on a locked sheet, unless the student has nothing on it."""
    if not (sheet.content["strokes"] or sheet.content["typed"]):
        return None

    written = insert(ArchivedSheet).values(
        id=uuid.uuid4(),
        sheet_id=sheet.id,
        content=sheet.content,
        content_hash=_hash(sheet.content),
        saved_at=sheet.saved_at,
        archived_at=now,
    )
    archived: uuid.UUID | None = await db.scalar(
        written.on_conflict_do_update(
            index_elements=["sheet_id", "content_hash"],
            set_={name: written.excluded[name] for name in ("saved_at", "archived_at")},
        ).returning(ArchivedSheet.id)
    )
    return archived


async def _replace(db: AsyncSession, sheet: Sheet, content: dict[str, Any], event: str, now: datetime) -> None:
    """The revision goes on, so a save built on the sheet that was there is still a conflict (D109)."""
    sheet.content = content
    sheet.revision += 1
    sheet.saved_at = now
    await db.flush()
    await record_event(db, LEDGER, event, record_id=sheet.id, record_version=sheet.revision)


async def start_new_sheet(
    db: AsyncSession, student_id: uuid.UUID, operation_id: uuid.UUID, asked: SheetClear
) -> OperationResult:
    """Archive the student's sheet and leave a clean one in its place. A sheet that is clean already stays as it is.

    Raises:
        ActivityNotFoundError: The library has no such activity.
    """
    clean = SheetContent(strokes=[], typed=[]).model_dump(mode="json")

    async def work() -> SheetReplaced:
        activity_id = await _where_kept(db, student_id, asked.activity_id)
        sheet = await _sheet(db, student_id, activity_id, lock=True)
        if sheet is None:
            return SheetReplaced(activity_id=activity_id, revision=0, archived_sheet_id=None)

        now = datetime.now(UTC)
        archived = await _put_away(db, sheet, now)
        if sheet.content != clean:
            await _replace(db, sheet, clean, SHEET_CLEARED, now)

        return SheetReplaced(activity_id=activity_id, revision=sheet.revision, archived_sheet_id=archived)

    return await run_once(
        db,
        LEDGER,
        actor=f"student:{student_id}",
        operation_id=operation_id,
        action="practice.sheet.new",
        body=asked,
        status_code=200,
        work=work,
    )


async def list_archived_sheets(db: AsyncSession, student_id: uuid.UUID, activity_id: str) -> ArchivedSheetList:
    """The student's archived sheets on an activity, the last one put away first.

    Raises:
        ActivityNotFoundError: The library has no such activity.
    """
    kept_under = await _where_kept(db, student_id, activity_id)
    columns = (ArchivedSheet.id, ArchivedSheet.saved_at, ArchivedSheet.archived_at, ArchivedSheet.restored_at)
    found = await db.execute(
        select(*columns)
        .join(Sheet, Sheet.id == ArchivedSheet.sheet_id)
        .where(Sheet.student_id == student_id, Sheet.activity_id == kept_under)
        .order_by(ArchivedSheet.archived_at.desc(), ArchivedSheet.id)
    )

    return ArchivedSheetList(
        activity_id=kept_under,
        archived_sheets=[ArchivedSheetRead.model_validate(row, from_attributes=True) for row in found],
    )


async def activity_of_archived(db: AsyncSession, student_id: uuid.UUID, archived_id: uuid.UUID) -> str:
    """
    Raises:
        NoArchivedSheetError: The student has no such archived sheet.
    """
    activity_id: str | None = await db.scalar(
        select(Sheet.activity_id)
        .join(ArchivedSheet, ArchivedSheet.sheet_id == Sheet.id)
        .where(ArchivedSheet.id == archived_id, Sheet.student_id == student_id)
    )
    if activity_id is None:
        raise NoArchivedSheetError(f"no archived sheet {archived_id}")

    return activity_id


async def restore_sheet(
    db: AsyncSession, student_id: uuid.UUID, operation_id: uuid.UUID, asked: SheetRestore
) -> OperationResult:
    """Make an archived sheet the current one. What was on the sheet is archived first, and the archived row stays.

    Raises:
        NoArchivedSheetError: The student has no such archived sheet.
    """

    async def work() -> SheetReplaced:
        # The sheet is locked first, as in every other write, and the archive read after it.
        sheet = await db.scalar(
            select(Sheet)
            .join(ArchivedSheet, ArchivedSheet.sheet_id == Sheet.id)
            .where(ArchivedSheet.id == asked.archived_sheet_id, Sheet.student_id == student_id)
            .with_for_update(of=Sheet)
            .execution_options(populate_existing=True)
        )
        if sheet is None:
            raise NoArchivedSheetError(f"no archived sheet {asked.archived_sheet_id}")

        now = datetime.now(UTC)
        put_away = await _put_away(db, sheet, now)
        archived = await db.get_one(ArchivedSheet, asked.archived_sheet_id, populate_existing=True)
        archived.restored_at = now
        await _replace(db, sheet, archived.content, SHEET_RESTORED, now)

        return SheetReplaced(activity_id=sheet.activity_id, revision=sheet.revision, archived_sheet_id=put_away)

    return await run_once(
        db,
        LEDGER,
        actor=f"student:{student_id}",
        operation_id=operation_id,
        action="practice.sheet.restore",
        body=asked,
        status_code=200,
        work=work,
    )


async def read_rejected_copy(db: AsyncSession, student_id: uuid.UUID, copy_id: uuid.UUID) -> RejectedCopyRead:
    """Work of this student that a conflict refused.

    Raises:
        NoRejectedCopyError: The student has no such copy.
    """
    found = await db.execute(
        select(RejectedSheetCopy, Sheet.activity_id)
        .join(Sheet, Sheet.id == RejectedSheetCopy.sheet_id)
        .where(RejectedSheetCopy.id == copy_id, Sheet.student_id == student_id)
    )
    row = found.one_or_none()
    if row is None:
        raise NoRejectedCopyError(f"no copy {copy_id}")

    copy = row.RejectedSheetCopy
    return RejectedCopyRead(
        id=copy.id,
        activity_id=row.activity_id,
        base_revision=copy.base_revision,
        rejected_at=copy.rejected_at,
        **copy.content,
    )
