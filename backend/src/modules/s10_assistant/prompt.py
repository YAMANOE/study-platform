"""What is sent to the model, all of it. Nothing says who the student is.

Sent: the rules below; the grade and the subject; the book's title and the page; the passages chosen from the book; the
hints the student opened, and the solution if they opened it; the ways of explaining they chose; the last turns of this
conversation; and their question, with phone numbers, emails, links and long numbers taken out.
"""

import json
import re
from collections.abc import Mapping, Sequence
from pathlib import Path

from ..s12_agent_ops.model.port import Prompt, Turn
from .constants import HISTORY_TURN_LENGTH, HISTORY_TURNS, MAX_OUTPUT_TOKENS, Mode
from .context import Situation, Source

NO_SOURCE = "NO_SOURCE"

HERE = Path(__file__).parent
RULES = (HERE / "rules_ar.txt").read_text().strip()
EXPLAIN_BACK = (HERE / "rules_explain_back_ar.txt").read_text().strip()

PRIVATE = (
    (re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+"), "[بريد محذوف]"),
    (re.compile(r"(?:https?://|www\.)\S+"), "[رابط محذوف]"),
    (re.compile(r"(?<![\d.])\+?[\d٠-٩](?:[ -]?[\d٠-٩]){8,}(?![\d.])"), "[رقم محذوف]"),
)


def without_private(text: str) -> str:
    """The text without what could name or reach a person: an email, a link, a phone or an identity number."""
    for pattern, instead in PRIVATE:
        text = pattern.sub(instead, text)

    return text


def build(
    seen: Situation,
    sources: Sequence[Source],
    *,
    mode: Mode,
    preferences: Mapping[str, str],
    history: Sequence[tuple[str, str]],
) -> Prompt:
    """The whole of what the model is given. ``history`` is of who spoke and what, the oldest first."""
    place = seen.place
    asked = {
        "grade": seen.index.grade,
        "subject": seen.subject,
        "place": None
        if place is None
        else {
            "book": seen.index.title,
            "kind": seen.index.kind,
            "page": next((key for key, value in seen.index.by_printed.items() if value == place.page), None),
            "view": place.view,
            "selected_text": without_private(place.selected_text) if place.selected_text else None,
        },
        "question": "\n".join(dict.fromkeys(word for word in seen.words if word)) or None,
        "solution_is_closed": seen.has_unsolved_question and (bool(seen.closed) or not seen.solutions),
        "part_not_settled": seen.unsettled,
        "opened_hints": seen.hints_opened,
        "preferences": dict(preferences),
        "sources": [_source(one) for one in sources],
        "student_says": without_private(seen.text),
    }
    turns = [Turn("system", RULES + (f"\n\n{EXPLAIN_BACK}" if mode is Mode.EXPLAIN_BACK else ""))]
    turns += [
        Turn("assistant" if author == "assistant" else "user", without_private(text)[:HISTORY_TURN_LENGTH])
        for author, text in history[-HISTORY_TURNS:]
    ]
    turns.append(Turn("user", json.dumps(asked, ensure_ascii=False)))

    return Prompt(turns=turns, max_output_tokens=MAX_OUTPUT_TOKENS)


def _source(one: Source) -> dict[str, object]:
    if one.solution is None:
        text = one.passage.text
        if one.passage.heading and one.passage.heading not in text:
            text = f"{one.passage.heading}\n{text}"
        return {"n": one.n, "from": "book", "page": one.passage.printed_page_number, "kind": one.passage.kind, "text": text}

    steps = [f"{step.text} {f'({step.reason})' if step.reason else ''}".strip() for step in one.solution.steps]

    return {
        "n": one.n,
        "from": one.solution.source,
        "page": one.passage.printed_page_number,
        "kind": "solution",
        "text": "\n".join([*steps, *([f"الناتج: {one.solution.result}"] if one.solution.result else [])]),
    }
