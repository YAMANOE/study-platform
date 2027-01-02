"""Made-up questions on a made-up book, written as the generator and the checker write their files."""

import json
from pathlib import Path
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from src.modules.s07_quality.load_questions import load
from src.modules.s07_quality.question_files import hashes_of, read_generated
from src.modules.s07_quality.question_rules import Stock
from src.modules.s07_quality.schemas import LoadReport
from tests.integration.library.conftest import BOOK, Shelf, record

CONFIRMED = "مؤكَّد"
FIRST_PAGE, NEXT_FIRST_PAGE = 10, 13
"""The sheets the two lessons start on. A sheet's printed number is two less."""


async def fill_library(shelf: Shelf, db: AsyncSession, title: str = "الرياضيات") -> None:
    """Two lessons: sheets 10 to 12, and 13 to 14."""
    for page in (13, 14):
        content = record(page)
        content["sections"][1] = {
            "kind": "lesson",
            "number": "3",
            "name": "درس آخر",
            "parent": "1",
            "starts_on_page": 13,
            "ends_on_page": 14,
        }
        shelf.put(page, content)
    shelf.describe(title=title)
    await shelf.load(db)


def question(number: int, **changes: Any) -> dict[str, Any]:
    """«GM-001» and so on. The right option is always c."""
    return {
        "id": f"GM-{number:03d}",
        "sequence": number,
        "unit": 1,
        "lesson": 2,
        "model": None,
        "parallels": f"MATH-U1-2.{number}",
        "book": BOOK,
        "book_page": "8-9",
        "difficulty": "أساسي",
        "skill": f"مهارة {number}",
        "type": "اختيار من متعدد",
        "text": f"كم يساوي $1+{number}$؟",
        "options": [
            {"id": "a", "text": f"${number}$", "correct": False, "misconception": "نسيان الواحد"},
            {"id": "b", "text": f"${number + 2}$", "correct": False, "misconception": "جمع اثنين"},
            {"id": "c", "text": f"${number + 1}$", "correct": True},
            {"id": "d", "text": f"${number + 10}$", "correct": False, "misconception": "جمع عشرة"},
        ],
        "answer": "c",
        "solution": ["نجمع", f"$1+{number}={number + 1}$"],
        "hints": [f"تلميح أول {number}", f"تلميح ثانٍ {number}"],
        "evidence": [{"element_id": f"{BOOK}/p010/p1", "sentence": "SECRET SENTENCE"}],
        "contains_verse_or_hadith": False,
        "figure": None,
        "depends_on": None,
        "status": "اجتاز الفحص الآلي، ينتظر الفاحص المستقل",
        "bank_text": "SECRET BANK TEXT",
        **changes,
    }


def verdict(question_id: str, said: str = CONFIRMED, **changes: Any) -> dict[str, Any]:
    return {
        "id": question_id,
        "my_answer": "c",
        "generator_answer": "c",
        "agree": True,
        "proof": "SECRET PROOF",
        "verdict": said,
        **changes,
    }


class Sets:
    """The folders of the two agents."""

    def __init__(self, root: Path) -> None:
        self.root = root

    def generated(self, questions: list[dict[str, Any]], name: str = "set") -> Path:
        directory = self.root / "run" / name
        directory.mkdir(parents=True, exist_ok=True)
        (directory / "generated.json").write_text(json.dumps(questions, ensure_ascii=False))
        return directory

    def checked(self, verdicts: list[dict[str, Any]], name: str = "set", **summary: Any) -> Path:
        directory = self.root / "check" / name
        directory.mkdir(parents=True, exist_ok=True)
        (directory / "compare.json").write_text(json.dumps(verdicts, ensure_ascii=False))
        (directory / "summary.json").write_text(json.dumps(summary, ensure_ascii=False))
        return directory

    def ledger(self, generated: Path, checked: Path, **changes: str | None) -> Path:
        """The line the orchestrator writes when the checker hands back."""
        line = {
            "generator_agent": "writer",
            "checker_agent": "checker",
            **hashes_of(checked, read_generated(generated)),
            "recorded_by": "orchestrator",
            "use": "full",
            **changes,
        }
        line = {name: value for name, value in line.items() if value is not None}
        file = self.root / "ledger.jsonl"
        with file.open("a", encoding="utf-8") as lines:
            lines.write(json.dumps(line) + "\n")
        return file

    async def load(
        self,
        db: AsyncSession,
        questions: list[dict[str, Any]],
        verdicts: list[dict[str, Any]] | None = None,
        *,
        name: str = "set",
        scripture_digests: Path | None = None,
        page_records: Path | None = None,
        stock: Stock = Stock.PRACTICE,
        said: dict[str, str | None] | None = None,
        **summary: Any,
    ) -> LoadReport:
        """Every question confirmed and given full use, unless told otherwise. ``said`` changes the line of the ledger."""
        if verdicts is None:
            verdicts = [verdict(one["id"]) for one in questions]
        if summary == PASSED:
            summary = {"options_only_gate": {"result": "passed", "guessed": 0, "tried": len(questions)}}
        generated, checked = self.generated(questions, name), self.checked(verdicts, name, **summary)
        return await load(
            db,
            generated=generated,
            checked=checked,
            ledger=self.ledger(generated, checked, **(said or {})),
            full=(said or {}).get("use", "full") == "full",
            scripture_digests=scripture_digests,
            page_records=page_records,
            stock=stock,
        )


PASSED = {"options_only_gate": {"result": "passed", "guessed": 0, "tried": 1}}
"""Of a set of one. ``Sets.load`` counts its own."""
FAILED = {"options_only_gate": {"result": "failed", "guessed": 51, "tried": 100}}
