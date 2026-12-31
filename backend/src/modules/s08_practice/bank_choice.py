"""Choosing the next question of the bank for one student, as a rule without a database (D66, D72, D75)."""

from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime

from ..s06_content_prep.question_content import Placed
from .constants import SOLVED_RECENTLY


@dataclass(frozen=True)
class Met:
    """What a student did with a question they were given, over all the times."""

    last_at: datetime
    solved_at: datetime | None
    """The last time they got it right."""


def choose(
    candidates: Sequence[Placed],
    met: Mapping[str, Met],
    reveals: Collection[tuple[str, str]],
    now: datetime,
    *,
    ahead: Sequence[Placed] = (),
    limit: int = 1,
    new_only: bool = False,
) -> list[Placed]:
    """Up to ``limit`` of the candidates, best first.

    Questions the student never met come first, in the order of the candidates. One whose answer a question they met gives
    away is left out, and so is one that would give away a question still ahead of them, which ``ahead`` lists. After the
    new ones come those they met and did not solve, the longest ago first. What they solved lately does not come at all.
    ``new_only`` is for an exam: nothing the student has seen may be in it (D131).
    """
    gives_away: dict[str, set[str]] = {}
    for revealing, revealed in reveals:
        gives_away.setdefault(revealing, set()).add(revealed)
    given_away = {revealed for one in met for revealed in gives_away.get(one, ())}
    seen = set(met)

    chosen: list[Placed] = []
    for one in candidates:
        if len(chosen) == limit:
            break
        spoils = gives_away.get(one.question_id, set())
        waiting = {other.question_id for other in ahead if other.order < one.order} - seen
        if one.question_id in seen or one.question_id in given_away or spoils & waiting:
            continue
        chosen.append(one)
        seen.add(one.question_id)
        given_away |= spoils

    if new_only:
        return chosen

    def due(question_id: str) -> bool:
        solved_at = met[question_id].solved_at
        return solved_at is None or now - solved_at >= SOLVED_RECENTLY

    again = [one for one in candidates if one.question_id in met and due(one.question_id)]

    return [*chosen, *sorted(again, key=lambda one: met[one.question_id].last_at)][:limit]
