"""What S07's release must be before S09 takes it."""

import json
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from src.modules.s07_quality.exam_release import ExamRelease, ReleaseError, read_release
from src.modules.s09_exams.schemas import PaperQuestion
from tests.integration.exams.helpers import SVG, release

LESSON = {"book_id": "MT11_SE1", "first_page": 6}
PLACE = {"book_id": "MT11_SE1", "page": 8}


def changed(**question: Any) -> dict[str, Any]:
    made = release()
    made["questions"][0] |= question
    return made


def test_a_good_one():
    made = ExamRelease.model_validate(release())

    assert made.approved
    assert not ExamRelease.model_validate(changed(approved_by=None)).approved


@pytest.mark.parametrize(
    "bad",
    [
        changed(answer="z"),
        changed(options=[{"id": "a", "text": "1"}]),
        changed(options=[{"id": "a", "text": "1"}, {"id": "a", "text": "2"}]),
        changed(options=[{"id": "a", "text": "1", "why_wrong": "x"}, {"id": "b", "text": "2"}]),
        changed(text="كم $x"),
        changed(solution=[]),
        changed(hint="x"),
        changed(id="q2"),
        release(kind="lesson"),
        release(kind="lesson", lesson=LESSON, lessons=[LESSON]),
        release(lessons=[LESSON, LESSON]),
        changed(lesson=LESSON),
        changed(place=PLACE | {"boxes": [[0.1, 0.5, 0.9, 0.4]]}),
        changed(place=PLACE | {"boxes": [[0.1, 0.2, 90, 0.4]]}),
        release(kind="simulation"),
        release(duration_minutes=0),
        release(grade=10),
    ],
)
def test_what_is_refused(bad: dict[str, Any]):
    with pytest.raises(ValidationError):
        ExamRelease.model_validate(bad)


@pytest.mark.parametrize(
    "svg",
    [
        "not xml",
        "<html/>",
        SVG.replace("</svg>", "<script>1</script></svg>"),
        SVG.replace("</svg>", "<foreignObject/></svg>"),
        SVG.replace("<path", '<path onload="x()"'),
        SVG.replace("</svg>", '<image href="https://example.com/a.png"/></svg>'),
        SVG.replace("</svg>", '<path style="fill:url(https://example.com/a)"/></svg>'),
        '<!DOCTYPE svg [<!ENTITY a "b">]>' + SVG,
        SVG.replace("</svg>", "<!--" + "x" * 300_000 + "--></svg>"),
    ],
)
def test_a_figure_that_is_more_than_a_drawing(svg: str):
    with pytest.raises(ValidationError):
        ExamRelease.model_validate(changed(figure={"svg": svg}))


def test_a_file_that_is_none(tmp_path: Path):
    with pytest.raises(ReleaseError):
        read_release(tmp_path / "none.json")
    (tmp_path / "bad.json").write_text(json.dumps(changed(answer="z")))
    with pytest.raises(ReleaseError, match=r"bad\.json"):
        read_release(tmp_path / "bad.json")


def test_a_question_on_the_paper_has_no_room_for_an_answer():
    assert set(PaperQuestion.model_fields) == {"id", "text", "figure", "options", "marks"}
    assert PaperQuestion.model_config["extra"] == "forbid"
