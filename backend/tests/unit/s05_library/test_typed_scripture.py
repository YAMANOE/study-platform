"""Every word here is made up. Nothing is a verse or a hadith."""

from typing import Any

import pytest

from src.modules.s05_library.typed_scripture import typed_in, typed_in_element
from src.modules.s10_assistant import scripture

INVENTED = "سلم معدني طويل لامع"


@pytest.fixture(autouse=True)
def a_made_up_list(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(scripture, "_digests", lambda: scripture.digest(INVENTED.split()))


@pytest.mark.parametrize(
    "element",
    [
        {"text": "فوقه سُلَّمٌ معدنيٌّ طويلٌ لامعٌ في البيت"},
        {"text": "نص", "text_layer": INVENTED},
        {"text": "نص", "cells": [["خلية", {"text": INVENTED}]]},
        {"text": "كلمة\u06de"},
        {"text": "\ufd3fقلم أزرق\ufd3e"},
        {"text": "قال ﷺ: «قلم أزرق»"},
        {"text": "قلم أزرق", "unresolved": "[HADITH] من الصورة"},
        {"text": "[نص حديث] قلم أزرق", "unresolved": "[HADITH]"},
        {"text": "قلم أزرق", "unresolved": "2 حديث: مصدر"},
    ],
)
def test_typed_wording_is_named(element: dict[str, Any]):
    assert typed_in_element({"id": "x", **element}) is not None


@pytest.mark.parametrize(
    "element",
    [
        {"text": "فوقه سلم معدني طويل"},
        {"text": "[نص حديث] (المصدر، 12)", "unresolved": "[HADITH] من الصورة"},
        {"text": "شرح يضم [كلمة قرآنية] هنا", "unresolved": "[CONTAINS] p1.v1"},
        {"text": "نص", "text_layer": "قال ﷺ: «.» ثم شرح «كلمة»"},
        {"text": "نص", "unresolved": INVENTED},
        {"text": "\ufd3f[نص قرآني]\ufd3e"},
        {"text": None},
    ],
)
def test_the_rest_passes(element: dict[str, Any]):
    assert typed_in_element({"id": "x", **element}) is None


def test_it_looks_inside_solutions_and_hints():
    assert typed_in({"steps": [{"text": f"لأن {INVENTED}"}]}) == "words of a verse"
    assert typed_in({"steps": [{"text": "نجمع", "reason": None}]}) is None
