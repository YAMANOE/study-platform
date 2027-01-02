"""Reading a generator's folder and a checker's folder, as the agents write them. Nothing is decided here.

Both agents work outside the repository, and each checker wrote its file a little differently. This is the one place that
knows how.
"""

import hashlib
import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Annotated, Any

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, TypeAdapter, ValidationError

from ..s06_content_prep.question_content import LABEL_MAX_LENGTH, PATTERN_ID_PATTERN, ProtectedPlace, QuestionContent
from .exam_release import ReleasedFigure
from .exceptions import QuestionLoadError
from .protected_wording import CHECKER_FOUND
from .question_rules import Grant, OptionsOnly, Reason, Why
from .schemas import CheckEvidence

Label = Annotated[str, Field(min_length=1, max_length=LABEL_MAX_LENGTH, pattern=r"\S")]
PatternId = Annotated[str, StringConstraints(pattern=PATTERN_ID_PATTERN)]
GRANTS_FULL_USE = "orchestrator"
"""Who gives out the work, and alone may open more than practice."""
SPECIALIST_CLEARED = "الآن"
"""What the checker of a religious subject writes when a student may see the question without a specialist."""


class _Read(BaseModel):
    model_config = ConfigDict(extra="ignore")


class _Option(_Read):
    id: str
    text: str
    correct: bool
    misconception: str | None = None


class _Figure(_Read):
    file: str


class _Region(_Read):
    page: int
    element: str | None = None
    boxes: list[tuple[float, float, float, float]] = []


class GeneratedRecord(_Read):
    """One entry of ``generated.json``. Fields that are not named here are not taken over."""

    id: str
    sequence: Annotated[int, Field(ge=1)]
    unit: int | None = None
    lesson: int | str | None = None
    model: int | None = None
    parallels: list[PatternId] | PatternId | None = None
    level_analogue: PatternId | None = None
    book: str
    book_page: str
    difficulty: Label
    skill: Label
    type: str
    text: str
    passage: str | None = None
    options: list[_Option]
    answer: str
    solution: list[str]
    hints: list[str]
    evidence: Any = None
    figure: _Figure | None = None
    depends_on: str | None = None
    contains_verse_or_hadith: bool
    needs_verse_image: bool = False
    protected_region: _Region | None = None
    depends_on_diacritics: bool = False
    sequence_path: str | None = None
    status: str
    repair: Any = None

    @property
    def path(self) -> int:
        if self.model is not None:
            return 2
        return 1 if self.sequence_path == "إضافي" else 0

    @property
    def pattern_ids(self) -> list[str]:
        """The places it follows, and for a mixed paper the like one in the lessons. An addition for a skill the bank lacks
        follows none."""
        named = self.parallels if isinstance(self.parallels, list) else [self.parallels]

        return list(dict.fromkeys(one for one in (*named, self.level_analogue) if one))

    @property
    def elements(self) -> list[str]:
        listed = self.evidence if isinstance(self.evidence, list) else []

        return [one["element_id"] for one in listed if isinstance(one, dict) and isinstance(one.get("element_id"), str)]

    @property
    def printed_pages(self) -> list[int]:
        """«119-120,127» as numbers.

        Raises:
            ValueError: It is not a list of pages.
        """
        pages: list[int] = []
        for part in self.book_page.split(","):
            match = re.fullmatch(r"\s*(\d{1,4})(?:\s*[-–]\s*(\d{1,4}))?\s*", part)
            if match is None:
                raise ValueError(f"{self.book_page!r} is not a list of pages")
            first, last = int(match[1]), int(match[2] or match[1])
            if not first <= last <= first + 20:
                raise ValueError(f"{self.book_page!r} is not a list of pages")
            pages += range(first, last + 1)

        return sorted(set(pages))

    @property
    def protected_place(self) -> ProtectedPlace | None:
        return ProtectedPlace(**self.protected_region.model_dump()) if self.protected_region is not None else None

    def texts(self) -> list[str]:
        """Every sentence of it a student could meet."""
        return [
            self.text,
            self.passage or "",
            *self.solution,
            *self.hints,
            *(part for option in self.options for part in (option.text, option.misconception or "")),
        ]

    def content(self, directory: Path) -> QuestionContent:
        """
        Raises:
            ValueError: It is not one question with four options, one answer, a solution and two hints.
        """
        if [option.id for option in self.options if option.correct] != [self.answer]:
            raise ValueError("the option marked correct is not the answer, or there is more than one")
        figure = None
        if self.figure is not None:
            place = (directory / self.figure.file).resolve()
            if not place.is_relative_to(directory.resolve()):
                raise ValueError("the figure is outside the folder")
            try:
                figure = ReleasedFigure(svg=place.read_text(encoding="utf-8"))
            except OSError as error:
                raise ValueError(f"no figure {self.figure.file}") from error

        return QuestionContent.model_validate(
            {
                "stem": self.text,
                "passage": self.passage or None,
                "figure": figure,
                "options": [
                    {"id": one.id, "text": one.text, "why_wrong": None if one.correct else one.misconception}
                    for one in self.options
                ],
                "answer": self.answer,
                "solution": self.solution,
                "hints": self.hints,
            }
        )

    def generator_reasons(self) -> list[Why]:
        """What the generator itself says against it."""
        if self.status.startswith("محجوز"):
            return [Why(Reason.GENERATOR_HELD, self.status)]
        if self.status.startswith("فاشل"):
            return [Why(Reason.GENERATOR_FAILED, self.status)]
        if not self.status.startswith("اجتاز"):
            raise ValueError("the status is none a generator writes")

        return []


@dataclass(frozen=True)
class Verdict:
    """What the independent checker says about one question."""

    generator_answer: str | None
    confirmed: bool
    reasons: list[Why]
    evidence: CheckEvidence
    wording_found: bool
    """It says that the question repeats words of a verse."""
    wording_cleared: bool
    """It says outright that the question repeats none."""
    specialist_asked: bool
    """Whether it says if a student may see the question without a specialist."""


@dataclass(frozen=True)
class CheckedSet:
    file_hash: str
    grant: Grant
    verdicts: dict[str, Verdict]
    options_only: OptionsOnly
    options_guessed: int | None
    options_tried: int | None
    reveals: set[tuple[str, str]] | None
    """Pairs of which the first gives the second away. ``None`` when the checker did not look."""
    leaks: set[tuple[str, str]]
    """Those among them the checker counts as a fault. Two questions on the same fact it let pass."""


@dataclass(frozen=True)
class GeneratedSet:
    directory: Path
    file_hash: str
    records: list[GeneratedRecord]
    broken: list[tuple[str, str]] = field(default_factory=list)
    """Entries that are not of the shape, with why."""
    repeated: set[str] = field(default_factory=set)


def _read(path: Path) -> tuple[bytes, Any]:
    try:
        content = path.read_bytes()
        return content, json.loads(content)
    except (OSError, ValueError) as error:
        raise QuestionLoadError(f"{path}: {error}") from error


def problem_in(error: ValueError) -> str:
    """What is wrong, without repeating what the question says."""
    if isinstance(error, ValidationError):
        return "; ".join(f"{'.'.join(map(str, one['loc']))}: {one['msg']}" for one in error.errors(include_input=False)[:3])

    return str(error)


def read_generated(directory: Path) -> GeneratedSet:
    """
    Raises:
        QuestionLoadError: The folder holds no list of questions.
    """
    content, listed = _read(directory / "generated.json")
    if not isinstance(listed, list) or not listed:
        raise QuestionLoadError(f"{directory / 'generated.json'}: not a list of questions")

    adapter = TypeAdapter(GeneratedRecord)
    found = GeneratedSet(directory, hashlib.sha256(content).hexdigest(), [])
    seen: set[str] = set()
    for number, entry in enumerate(listed, 1):
        name = str(entry.get("id")) if isinstance(entry, dict) else f"entry {number}"
        if name in seen:
            found.repeated.add(name)
        seen.add(name)
        try:
            found.records.append(adapter.validate_python(entry))
        except ValidationError as error:
            found.broken.append((name, problem_in(error)))

    return found


def read_checked(directory: Path, generated: GeneratedSet, ledger: Path) -> CheckedSet:
    """
    Raises:
        QuestionLoadError: There are no verdicts, one cannot be understood, or the ledger does not vouch for them.
    """
    path = directory / "compare.json"
    content, listed = _read(path)
    summary_content, summary = _read(directory / "summary.json")
    grant = _vouched_for(
        ledger,
        {
            "compare_sha256": hashlib.sha256(content).hexdigest(),
            "summary_sha256": hashlib.sha256(summary_content).hexdigest(),
            "generated_sha256": generated.file_hash,
        },
    )
    if not isinstance(listed, list) or not isinstance(summary, dict):
        raise QuestionLoadError(f"{directory}: not the files of a checker")
    try:
        verdicts = {entry["id"]: _verdict(entry) for entry in listed}
    except (KeyError, TypeError, ValueError) as error:
        raise QuestionLoadError(f"{path}: {error!r}") from error
    if len(verdicts) != len(listed):
        raise QuestionLoadError(f"{path}: a question is judged twice")

    return CheckedSet(
        file_hash=hashlib.sha256(content).hexdigest(),
        grant=grant,
        verdicts=verdicts,
        # A checker of a repair judges what changed, and its pairs may name the questions that did not.
        **_reveals(summary, sorted({*verdicts, *(one.id for one in generated.records)})),
        **_options_only(summary),
    )


def _vouched_for(ledger: Path, hashes: dict[str, str]) -> Grant:
    """Whoever gave the work out writes a line when a checker hands back: who wrote, who checked, the files as they were,
    and what the set may be used for.

    Raises:
        QuestionLoadError: No line names these verdicts, a file has changed since, one agent did both, or ``use``
            is not theirs to give.
    """
    try:
        lines = [json.loads(line) for line in ledger.read_text(encoding="utf-8").splitlines() if line.strip()]
        named = [line for line in lines if line.get("compare_sha256") == hashes["compare_sha256"]]
    except (OSError, ValueError, AttributeError) as error:
        raise QuestionLoadError(f"{ledger}: {error!r}") from error
    if not named:
        raise QuestionLoadError(f"{ledger}: no line for this compare.json")
    line = named[-1]
    changed = [name.removesuffix("_sha256") for name, value in hashes.items() if line.get(name) != value]
    if changed:
        raise QuestionLoadError(f"{ledger}: changed since the checker handed back: {', '.join(changed)}")
    writer, checker = line.get("generator_agent"), line.get("checker_agent")
    if not writer or not checker or writer == checker:
        raise QuestionLoadError(f"{ledger}: the line has to name two different agents")
    try:
        grant = Grant(line.get("use", Grant.PRACTICE_ONLY))
    except ValueError as error:
        raise QuestionLoadError(f"{ledger}: {error}") from error
    if grant is Grant.FULL and line.get("recorded_by") != GRANTS_FULL_USE:
        raise QuestionLoadError(f"{ledger}: only the {GRANTS_FULL_USE} gives a set full use")

    return grant


def _verdict(entry: dict[str, Any]) -> Verdict:
    said = str(entry["verdict"])
    reasons: list[Why] = []
    if said.startswith("مرفوض"):
        reasons.append(Why(Reason.CHECKER_REJECTED, said))
    elif said.startswith(("محجوز", "يبقى محجوز")):
        reasons.append(Why(Reason.CHECKER_HELD, said))
    elif said != "مؤكَّد":
        raise ValueError(f"{entry['id']}: the verdict {said!r} is none a checker writes")
    # Whoever confirms has solved it, and says that both answers are one.
    if entry.get("agree") is False or (not reasons and entry.get("my_answer") != entry.get("generator_answer")):
        reasons.append(Why(Reason.ANSWERS_DIFFER))
    alone = entry.get("student_without_specialist")
    if alone is not None and alone != SPECIALIST_CLEARED:
        reasons.append(Why(Reason.SPECIALIST, f"يراها الطالب دون مختص: {alone}"))

    without_book = entry.get("answerable_without_book")
    notes = json.dumps([said, entry.get("note"), entry.get("notes"), entry.get("flaws")], ensure_ascii=False)

    return Verdict(
        generator_answer=entry.get("generator_answer"),
        confirmed=said == "مؤكَّد",
        reasons=reasons,
        evidence=CheckEvidence(
            answers_agree=entry.get("agree"),
            guessed_from_options=entry.get("guessed_by_program"),
            answerable_without_book=without_book
            if without_book is None or isinstance(without_book, bool)
            else without_book != "no",
        ),
        wording_found=entry.get("text_contains_verse_or_hadith_wording") is True or CHECKER_FOUND.search(notes) is not None,
        wording_cleared=entry.get("text_contains_verse_or_hadith_wording") is False,
        specialist_asked=alone is not None,
    )


def _options_only(summary: dict[str, Any]) -> dict[str, Any]:
    """The result of the options-only gate. Only a checker that says «passed» passes a set.

    ``options_only_gate`` is ``{"result": "passed" | "failed", "guessed": n, "tried": n}``. The first maths checker wrote
    its count under ``guess``, before the gate had a name: it is read as a failure, because no passing mark was agreed.
    """
    gate = summary.get("options_only_gate")
    if gate is None:
        guess = summary.get("guess")
        if not isinstance(guess, dict) or "program_seeing_options_only" not in guess:
            return {"options_only": OptionsOnly.NOT_MEASURED, "options_guessed": None, "options_tried": None}
        gate = {"result": "failed", "guessed": guess["program_seeing_options_only"], "tried": summary.get("checked")}
    try:
        result, guessed, tried = OptionsOnly(gate["result"]), int(gate["guessed"]), int(gate["tried"])
    except (KeyError, TypeError, ValueError) as error:
        raise QuestionLoadError(f"options_only_gate cannot be read: {error!r}") from error
    if not 0 <= guessed <= tried or not tried:
        raise QuestionLoadError("options_only_gate: more guessed than tried, or none tried")
    # One in four is chance. Two standard errors above it is no longer chance, whatever the file says.
    if result is OptionsOnly.PASSED and guessed / tried > 0.25 + 2 * (0.1875 / tried) ** 0.5:
        raise QuestionLoadError(f"options_only_gate says passed, and {guessed} of {tried} were guessed")

    return {"options_only": result, "options_guessed": guessed, "options_tried": tried}


def _reveals(summary: dict[str, Any], question_ids: list[str]) -> dict[str, Any]:
    """Who gives whose answer away. A pair on the same fact counts both ways, whichever comes first."""
    keys = ("leaks_earlier_to_later", "leaks_later_to_earlier", "same_fact_pairs")
    if not any(key in summary for key in keys):
        return {"reveals": None, "leaks": set()}
    prefix = question_ids[0].split("-")[0]
    earlier, later, same = (
        [tuple(one if "-" in one else f"{prefix}-{one}" for one in pair[:2]) for pair in summary.get(key, [])] for key in keys
    )
    # The checker lists both kinds with the earlier question first.
    leaks = {(a, b) for a, b in earlier} | {(b, a) for a, b in later}
    pairs = leaks | {pair for a, b in same for pair in ((a, b), (b, a))}
    unknown = {one for pair in pairs for one in pair} - set(question_ids)
    if unknown:
        raise QuestionLoadError(f"the checker's pairs name unknown questions: {', '.join(sorted(unknown))}")

    return {"reveals": pairs, "leaks": leaks}
