"""The stable operation id: one modifying request takes effect once, however often it is sent."""

import hashlib
import hmac
import json
import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Annotated, Any

from fastapi import Depends, Header, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from ...infrastructure.config.settings import settings
from .exceptions import BadRequestError, ResourceExistsError
from .ledger import Ledger

OPERATION_HEADER = "Idempotency-Key"
REPLAYED_HEADER = "Idempotency-Replayed"
ANONYMOUS = "anonymous"


class OperationIdRequiredError(BadRequestError):
    public_detail = f"Send an {OPERATION_HEADER} header with this request."
    code = "operation_id_required"


class OperationIdInvalidError(BadRequestError):
    public_detail = f"The {OPERATION_HEADER} header must be a UUID."
    code = "operation_id_invalid"


class OperationIdConflictError(ResourceExistsError):
    """The id was used before with different content (D207, case 1)."""

    public_detail = "This operation id was already used with different content."
    code = "operation_id_conflict"


def operation_id_from_header(
    value: Annotated[str | None, Header(alias=OPERATION_HEADER, description="A UUID, the same on every retry.")] = None,
) -> uuid.UUID:
    """The caller's operation id."""
    if not value:
        raise OperationIdRequiredError("no operation id")

    try:
        return uuid.UUID(value)
    except ValueError as error:
        raise OperationIdInvalidError("operation id is not a UUID") from error


OperationIdDep = Annotated[uuid.UUID, Depends(operation_id_from_header)]


@dataclass(frozen=True)
class OperationResult:
    """The answer to an operation, and whether it came from the record of an earlier one."""

    status_code: int
    body: Any
    replayed: bool

    def as_response(self) -> Response:
        headers = {REPLAYED_HEADER: "true"} if self.replayed else None

        return JSONResponse(self.body, status_code=self.status_code, headers=headers)


def fingerprint_of(action: str, body: BaseModel) -> str:
    """A keyed digest of what was asked.

    Keyed, because a body can hold a password and a plain digest of one could be guessed from
    the stored row.
    """
    content = json.dumps([action, body.model_dump(mode="json")], sort_keys=True, ensure_ascii=False)

    return hmac.new(settings.SECRET_KEY.encode(), content.encode(), hashlib.sha256).hexdigest()


async def run_once(
    db: AsyncSession,
    ledger: Ledger,
    *,
    actor: str,
    operation_id: uuid.UUID,
    action: str,
    body: BaseModel,
    status_code: int,
    work: Callable[[], Awaitable[BaseModel]],
) -> OperationResult:
    """Run ``work`` and store its answer in the same transaction, or return the stored answer.

    ``work`` uses ``db`` and must not commit. A second request with the same id that arrives
    while the first is running waits on the primary key, then reads the first one's answer.
    Work that raises is rolled back with its id, so the id can be tried again.

    Raises:
        OperationIdConflictError: The id was used before for something else.
    """
    operations = ledger.operations
    fingerprint = fingerprint_of(action, body)
    this_one = (operations.c.actor == actor) & (operations.c.operation_id == operation_id)

    try:
        claimed = await db.execute(
            insert(operations)
            .values(actor=actor, operation_id=operation_id, fingerprint=fingerprint)
            .on_conflict_do_nothing()
            .returning(operations.c.operation_id)
        )
        if claimed.first() is None:
            stored = (await db.execute(select(operations).where(this_one))).one()
            await db.rollback()
            if not hmac.compare_digest(stored.fingerprint, fingerprint):
                raise OperationIdConflictError("operation id reused with different content")

            return OperationResult(stored.status_code, stored.response, replayed=True)

        answer = (await work()).model_dump(mode="json")
        await db.execute(update(operations).where(this_one).values(status_code=status_code, response=answer))
        await db.commit()
    except BaseException:
        await db.rollback()
        raise

    return OperationResult(status_code, answer, replayed=False)
