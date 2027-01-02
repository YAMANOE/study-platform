"""What an exam in a file must pass before S09 takes it (D258, D279): no typed verse or hadith, and a line that vouches for it.

The file's own ``approved_by`` is a name anybody can type. The ledger is written by whoever gives out the work, outside the
repository, when an independent checker hands back. It catches mistakes and not a forger: on a shared database the loader is
run by the one who keeps the ledger.
"""

import json
import re
import xml.etree.ElementTree as ElementTree
from collections.abc import Iterable, Mapping, Sequence
from pathlib import Path

from .exam_release import ExamRelease, ReleasedQuestion, ReleaseError
from .protected_wording import Overlap, ProtectedWording

KEEPER = "orchestrator"
"""The only one who lets a set into an exam."""
LOOK_ALIKE = re.compile(
    "[\u00ad\u200b-\u200f\u202a-\u202e\u2060-\u2069\ufeff\u06a9\u06af\u06be\u06c0-\u06d5\ufb50-\ufd3d\ufd50-\ufdf9\ufdfb-\ufdff\ufe70-\ufefc]"
)
"""Invisible characters, Persian letters and ready-joined forms. Words written with them pass every comparison unseen, and no
honest file needs them. «ﷺ» is one sign of its own and is allowed."""


def _texts(question: ReleasedQuestion) -> list[str]:
    """Everything a student could read of it, what a drawing says included."""
    texts = [question.text, *question.solution, question.idea]
    for option in question.options:
        texts += [option.text, option.why_wrong]
    if question.figure is not None:
        root = ElementTree.fromstring(question.figure.svg)
        texts += [question.figure.description, " ".join(root.itertext())]
        texts += [value for node in root.iter() for value in node.attrib.values()]

    return [text for text in texts if text]


def refuse_scripture(
    release: ExamRelease, wording: ProtectedWording, pages_of: Mapping[str, Iterable[str]] | None = None
) -> None:
    """``pages_of`` names, by question, the pages whose printed verses and hadiths it is compared with: ``BOOK/p010``.

    Raises:
        ReleaseError: Words of a verse or a hadith are in it, or letters that would hide them. It says where, never what.
    """
    parts: list[tuple[str, Sequence[str]]] = [("its title or scope", [release.title, release.scope])]
    parts += [(question.id, _texts(question)) for question in release.questions]
    for name, texts in parts:
        if any(LOOK_ALIKE.search(text) for text in texts):
            raise ReleaseError(f"{release.id}: {name}: invisible, Persian or ready-joined characters")
        pages = pages_of.get(name, ()) if pages_of is not None else ()
        if wording.in_any(texts) or wording.overlap(texts, pages) is not Overlap.NONE:
            raise ReleaseError(f"{release.id}: {name}: words of a verse or a hadith")


def refuse_unvouched(ledger: Path, file_hash: str) -> None:
    """The last line that names the file by ``exam_sha256`` has to let it into an exam, and to name its writer, another agent
    who checked it, and the keeper, who is neither.

    Raises:
        ReleaseError: No line does.
    """
    try:
        lines = [json.loads(line) for line in ledger.read_text(encoding="utf-8").splitlines() if line.strip()]
        named = [line for line in lines if line.get("exam_sha256") == file_hash]
    except (OSError, ValueError, AttributeError) as error:
        raise ReleaseError(f"{ledger}: the ledger cannot be read") from error
    if not named:
        raise ReleaseError(f"{ledger}: no line for this exam as the file is now")
    line = named[-1]
    agents = [line.get(key) for key in ("generator_agent", "checker_agent", "recorded_by")]
    if any(not isinstance(one, str) or not one.strip() for one in agents):
        raise ReleaseError(f"{ledger}: the line has to name who wrote, who checked and who recorded")
    writer, checker, recorder = (str(one).strip().casefold() for one in agents)
    if len({writer, checker, recorder}) != len(agents):
        raise ReleaseError(f"{ledger}: the one who wrote, the one who checked and the one who recorded are three")
    if recorder != KEEPER or line.get("use") != "exam":
        raise ReleaseError(f"{ledger}: only the {KEEPER} lets a set into an exam, with use: exam")
