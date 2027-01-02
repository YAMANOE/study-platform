"""When another module needs the password typed before study leaves a device (D160): an exam under way.

S01 cannot ask S09, which stands on it. So the composition root names the question (``wiring/app.py``).
"""

import uuid
from collections.abc import Awaitable, Callable

from sqlalchemy.ext.asyncio import AsyncSession

Question = Callable[[AsyncSession, uuid.UUID], Awaitable[bool]]

_questions: list[Question] = []


def confirm_moves_when(question: Question) -> None:
    """Ask for the password at every move of study while ``question`` answers yes for the student. It only reads."""
    if question not in _questions:
        _questions.append(question)


async def must_confirm(db: AsyncSession, student_id: uuid.UUID) -> bool:
    for question in _questions:
        if await question(db, student_id):
            return True

    return False
