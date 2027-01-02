"""What the student's assistant can reach at all, read from its source (the owner's rule, 1 January 2027).

The staff's assistant, when there is one, is a module of its own with its own route, sign-in, tools and prompt. This one
has no tools, and cannot even name the modules that hold accounts, money, schools, support or staff.
"""

import ast
from dataclasses import fields
from pathlib import Path

from src.modules import s10_assistant
from src.modules.s10_assistant.rules import Asker
from src.modules.s12_agent_ops.model.port import Prompt, Turn

HERE = Path(s10_assistant.__file__).parent
REACHED = {
    "common",
    "s01_identity.student.routes",
    "s01_identity.study.access",
    "s04_entitlements",
    "s05_library",
    "s06_content_prep",
    "s08_practice",
    "s09_exams",
    "s11_progress",
    "s12_agent_ops",
}


def test_it_imports_nothing_of_accounts_money_schools_or_staff():
    for path in HERE.glob("*.py"):
        for node in ast.walk(ast.parse(path.read_text())):
            if isinstance(node, ast.ImportFrom) and node.level == 2 and node.module:
                assert any(f"{node.module}.".startswith(f"{one}.") for one in REACHED), f"{path.name}: {node.module}"
            assert not isinstance(node, ast.Import) or all(not one.name.startswith("src") for one in node.names)


def test_a_model_is_given_words_and_no_tools():
    assert {one.name for one in fields(Prompt)} == {"turns", "max_output_tokens"}
    assert {one.name for one in fields(Turn)} == {"role", "text"}
    assert {one.name for one in fields(Asker)} == {"student_id", "grade"}
