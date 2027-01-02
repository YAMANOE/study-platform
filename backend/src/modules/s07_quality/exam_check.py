"""What an exam in a file must pass before S09 takes it (D258, D279): no typed verse or hadith, and a line that vouches for it.

Both rules are the ones for a set of questions: ``protected_wording`` knows the words, and ``question_files.vouched_for`` reads
the ledger. Here is only what an exam adds.
"""

from collections.abc import Iterable, Mapping
from pathlib import Path

from ..s10_assistant.arabic import STRANGE
from .exam_release import ExamRelease, ReleaseError
from .exceptions import QuestionLoadError
from .protected_wording import SCRIPTURE_SUBJECTS, ProtectedWording
from .question_files import vouched_for
from .question_rules import Grant


def refuse_scripture(
    release: ExamRelease, wording: ProtectedWording, pages_of: Mapping[str, Iterable[str]] | None = None
) -> None:
    """``pages_of`` names, by question, the pages whose printed verses and hadiths it is compared with: ``BOOK/p010``.

    What may be chance is refused too, because no checker speaks here. Somebody who looked at the page clears it in
    ``cleared.jsonl``, under ``EXAM/QUESTION``, and the refusal names the digests to clear.

    Raises:
        ReleaseError: Words of a verse or a hadith are in it, or letters that would hide them. It says where, never what.
    """
    parts = {
        "title and scope": {"title": release.title, "scope": release.scope},
        **{one.id: one.fields() for one in release.questions},
    }
    near = release.subject in SCRIPTURE_SUBJECTS
    refused = []
    for name, fields in parts.items():
        pages = pages_of.get(name, ()) if pages_of is not None else ()
        found = wording.look(fields, pages, of=f"{release.id}/{name}", near=near)
        if found.certain or any(map(STRANGE.search, fields.values())):
            refused.append(name)
        elif found:
            refused.append(f"{name} (not certain: {', '.join(sorted(found.unsure))})")
    if refused:
        raise ReleaseError(f"{release.id}: words of a verse or a hadith, or letters that could hide some: {'; '.join(refused)}")


def refuse_unvouched(ledger: Path, file_hash: str) -> None:
    """
    Raises:
        ReleaseError: No line of the ledger lets this very file be an exam.
    """
    try:
        grant, _ = vouched_for(ledger, "exam_sha256", {"exam_sha256": file_hash})
    except QuestionLoadError as error:
        raise ReleaseError(str(error)) from error
    if grant is not Grant.EXAM:
        raise ReleaseError(f"{ledger}: the line gives the file another use than {Grant.EXAM}")
