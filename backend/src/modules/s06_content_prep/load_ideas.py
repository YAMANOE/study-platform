"""Build the ideas of a lesson with two agents, and load them.

    uv run python -m src.modules.s06_content_prep.load_ideas questions BOOK FIRST_PAGE OUT
    uv run python -m src.modules.s06_content_prep.load_ideas blind IDEAS OUT
    uv run python -m src.modules.s06_content_prep.load_ideas compare IDEAS PLACED
    uv run python -m src.modules.s06_content_prep.load_ideas load IDEAS PLACED
    uv run python -m src.modules.s06_content_prep.load_ideas confirm BOOK FIRST_PAGE

``questions`` writes what the first agent is given, and it answers with IDEAS. ``blind`` takes the grouping out for the
second agent, and it answers with PLACED. ``compare`` changes nothing. The files hold licensed material: they stay outside
the repository.
"""

import argparse
import asyncio
import sys
from collections.abc import Sequence
from pathlib import Path

from ...infrastructure.database.session import dispose_engine, local_session
from . import ideas


def describe(found: ideas.Compared) -> str:
    counts = ", ".join(f"{idea.rsplit('/', 1)[1]} {count}" for idea, count in sorted(found.per_idea.items()))

    return "\n".join(
        [
            f"Agreed on {len(found.agreed)} of {found.questions}: {found.agreement:.1%}, "
            f"{'passed' if found.passed else 'NOT passed'} ({ideas.MIN_AGREEMENT:.0%}).",
            f"Questions of each idea: {counts or 'none'}.",
            *(f"  {question_id}: first {one or 'none'}, second {other or 'none'}" for question_id, one, other in found.differ),
        ]
    )


async def _run(asked: argparse.Namespace) -> str:
    if asked.do == "compare":
        return describe(ideas.compare(ideas.read_grouped(asked.ideas), ideas.read_placed(asked.placed)))
    try:
        async with local_session() as db:
            if asked.do == "load":
                return describe(await ideas.load(db, asked.ideas, asked.placed))
            if asked.do == "confirm":
                return f"Confirmed {await ideas.confirm(db, asked.book, asked.first_page)} ideas."
            if asked.do == "questions":
                given = await ideas.questions_to_group(db, asked.book, asked.first_page)
            else:
                given = await ideas.questions_to_place(db, ideas.read_grouped(asked.ideas))
            asked.out.write_text(ideas.written(given), encoding="utf-8")
            return f"Wrote {len(given['questions'])} questions to {asked.out}."
    finally:
        await dispose_engine()


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build and load the ideas of a lesson.")
    steps = parser.add_subparsers(dest="do", required=True)
    for step, names in {
        "questions": ("book", "first_page", "out"),
        "blind": ("ideas", "out"),
        "compare": ("ideas", "placed"),
        "load": ("ideas", "placed"),
        "confirm": ("book", "first_page"),
    }.items():
        takes = steps.add_parser(step)
        for name in names:
            takes.add_argument(name, type={"book": str, "first_page": int}.get(name, Path))
    asked = parser.parse_args(argv)

    try:
        print(asyncio.run(_run(asked)))
    except ideas.IdeaFileError as error:
        print(f"Nothing was changed. {error}", file=sys.stderr)
        return 1

    return 0


if __name__ == "__main__":
    sys.exit(main())
