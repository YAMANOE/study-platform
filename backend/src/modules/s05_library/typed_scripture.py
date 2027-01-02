"""Words of a verse, a hadith or an athar typed in what is loaded: a student sees those in the page's own picture only (D258).

    uv run python -m src.modules.s05_library.typed_scripture --records DIR [--solutions FILE] [--hints FILE]
        --scripture-digests DIR [--out FILE]

``s07_quality.protected_wording`` is the check, the same for every loader. Here is what only a page adds: its reader's marks,
and words between ﴿ ﴾ or after the name of the Prophet. The command names the ids that hold some, and never a word of them. When
there are none, ``--out`` keeps the hash of every file it read, for a machine that has no digests (``load --scripture-check``).
"""

import argparse
import json
import re
import sys
from collections.abc import Iterable, Iterator, Sequence
from hashlib import sha256
from pathlib import Path
from typing import Any

from ...infrastructure.config.settings import settings
from ..s07_quality.protected_wording import LIMIT, ProtectedWording
from ..s10_assistant.arabic import readings

MARKED = re.compile(r"\[(?:QURAN|HADITH|ATHAR)\]|(?:قرآن|حديث|أثر)\s*:")
SHOWN_ALONE = re.compile(r"\[(?:QURAN|HADITH|ATHAR)\]")
"""The mark of an element that is the wording itself. The other marks also stand on a sentence that holds some."""
PLACEHOLDER = re.compile(r"\[(?:نص|كلمة|كلمات) [^\]]*\]")
PROPHET_QUOTED = re.compile("ﷺ[^.]*«[^»\\[]+»")
IN_BRACKETS = re.compile("\ufd3f([^\ufd3e]*)\ufd3e")
REFERENCE = re.compile(r"\([^)]*\)")
WORD = re.compile("[\u0621-\u064a\ufb50-\ufd3d\ufd40-\ufdff\ufe70-\ufefc\ue000-\uf8ff]")
GREETING = re.compile(r"الحمد لله ربّ? العالمين(?=\s*،?\s*والصلاة)")
"""How every preface opens. It is a greeting there, and no quotation."""
NOT_SHOWN = ("unresolved", "id", "parent_id")
READ_ON = ("printed_label", "title", "label", "text", "reason", "result")
"""The fields of an element that a page shows one after the other."""
LAYER = "text_layer"
"""The PDF's own text. Once the wording is taken out, its quotation marks stand around other words."""


def _strings(value: Any) -> Iterator[str]:
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict | list):
        for one in value.values() if isinstance(value, dict) else value:
            yield from _strings(one)


def typed_in(value: Any, wording: ProtectedWording, of: str) -> str | None:
    """Why some string in the value may not be stored, or nothing. ``of`` is the id of what it belongs to."""
    for raw in _strings(value):
        text = GREETING.sub("", raw)
        if why := wording.typed(text, of, near=of.startswith(settings.LIBRARY_SCRIPTURE_BOOKS)):
            return why
        if any(WORD.search(PLACEHOLDER.sub("", inside)) for inside in IN_BRACKETS.findall(text)):
            return "words between the brackets of a verse"

    return None


def _read_on(element: dict[str, Any]) -> Iterator[str]:
    """What an element says from one field to the next, and from one cell to the next along a table and down it."""
    yield " ".join(element.get(name) or "" for name in READ_ON)
    yield " ".join(one.get("content") or "" for one in element.get("segments") or [] if isinstance(one, dict))
    cells = [one for one in element.get("cells") or [] if isinstance(one, dict)]
    for way in (("row", "column"), ("column", "row")):
        yield " ".join(one.get("text") or "" for one in sorted(cells, key=lambda one: [one.get(name, 0) for name in way]))


def typed_in_element(element: dict[str, Any], wording: ProtectedWording) -> str | None:
    """The same for one element of a page record, whose reader may have marked it."""
    shown = {name: value for name, value in element.items() if name not in NOT_SHOWN}
    why = typed_in(shown, wording, element["id"]) or typed_in(list(_read_on(element)), wording, element["id"])
    plain = (plain for text in _strings({**shown, LAYER: None}) for plain, _ in readings(text))
    if why is None and any(map(PROPHET_QUOTED.search, plain)):
        return "a quotation after the name of the Prophet"
    note, text = element.get("unresolved") or "", element.get("text") or ""
    if why is None and MARKED.search(note) and text:
        if not PLACEHOLDER.search(text):
            return "marked as scripture, and its words are typed"
        if SHOWN_ALONE.search(note) and WORD.search(REFERENCE.sub("", PLACEHOLDER.sub("", text))):
            return "marked as scripture, and has words beside the placeholder"

    return why


def typed_in_record(record: dict[str, Any], wording: ProtectedWording, of: str) -> dict[str, str]:
    """Every id of a page record that holds typed wording, with why. What is no element is named after the page."""
    rest = {name: value for name, value in record.items() if name != "elements"}
    found = {of: typed_in(rest, wording, of), **{one["id"]: typed_in_element(one, wording) for one in record["elements"]}}

    return {name: why for name, why in found.items() if why}


def typed_in_files(records: Iterable[Path], by_id: Iterable[Path], wording: ProtectedWording) -> dict[str, str]:
    """The same for whole files: page records, and solutions or hints by the id of their question."""
    found: dict[str, str] = {}
    for file in records:
        found |= typed_in_record(json.loads(file.read_bytes()), wording, file.stem)
    for file in by_id:
        answers = json.loads(file.read_bytes()).items()
        found |= {question_id: why for question_id, said in answers if (why := typed_in(said, wording, question_id))}

    return found


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Name the ids that hold typed words of a verse, a hadith or an athar.")
    parser.add_argument("--records", type=Path, required=True)
    parser.add_argument("--solutions", type=Path)
    parser.add_argument("--hints", type=Path)
    parser.add_argument("--scripture-digests", type=Path, required=True)
    parser.add_argument("--out", type=Path, help="when nothing is found, keep the hashes of the files here")
    asked = parser.parse_args(argv)

    records, by_id = sorted(asked.records.glob("*.json")), [one for one in (asked.solutions, asked.hints) if one is not None]
    wording = ProtectedWording(digests=asked.scripture_digests)
    found = typed_in_files(records, by_id, wording)
    for name, why in sorted(found.items()):
        print(f"{name}: {why}")
    print(f"{len(records) + len(by_id)} files, {len(found)} ids with typed wording. {LIMIT}", file=sys.stderr)
    if found:
        return 1
    if asked.out is not None:
        hashes = {file.name: sha256(file.read_bytes()).hexdigest() for file in (*records, *by_id)}
        asked.out.write_text(json.dumps({"compared_with": wording.fingerprint, "files": hashes}, indent=1), encoding="utf-8")

    return 0


if __name__ == "__main__":
    sys.exit(main())
