"""No module reaches into another module's tables (D200, D250).

Read from the source with ``ast``, so an import inside a function counts too.
"""

import ast
import importlib
import re
from pathlib import Path

import pytest

from src.infrastructure.database.registry import import_models
from src.infrastructure.database.schemas import MODULE_SCHEMAS
from src.infrastructure.database.session import Base

SRC = Path(__file__).resolve().parents[3] / "src"
BOUNDARY = re.compile(r"^s\d{2}_\w+$")
PRIVATE = {"models", "ledger"}
"""What only the owner imports: its models, and the tables it publishes its events through."""


def _imported_names(tree: ast.AST, package: tuple[str, ...]) -> list[tuple[str, ...]]:
    """Every dotted name ``tree`` imports, made absolute, each imported member included."""
    found: list[tuple[str, ...]] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found += [tuple(alias.name.split(".")) for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            base = package[: len(package) - (node.level - 1)] if node.level else ()
            base += tuple(node.module.split(".")) if node.module else ()
            found += [(*base, alias.name) for alias in node.names]

    return found


def _boundary_in(name: tuple[str, ...]) -> tuple[str, tuple[str, ...]] | None:
    for index, part in enumerate(name):
        if BOUNDARY.match(part):
            return part, name[index + 1 :]

    return None


def violations_in(src: Path) -> list[str]:
    """``file: imported name`` for each import that crosses into another module's tables."""
    crossed = []
    for path in sorted(src.glob("modules/s[0-9][0-9]_*/**/*.py")):
        owner = path.relative_to(src / "modules").parts[0]
        package = ("src", *path.relative_to(src).parts[:-1])
        for name in _imported_names(ast.parse(path.read_text()), package):
            target = _boundary_in(name)
            if target is not None and target[0] != owner and PRIVATE & set(target[1]):
                crossed.append(f"{path.relative_to(src)}: {'.'.join(name)}")

    return crossed


def test_no_module_imports_another_modules_tables():
    assert violations_in(SRC) == []


@pytest.mark.parametrize(
    "line",
    [
        "from ..s01_identity.student.models import Student",
        "from ..s01_identity.student import models",
        "from src.modules.s01_identity.user.models import User",
        "import src.modules.s01_identity.user.models",
        "from ..s01_identity.ledger import LEDGER",
        "def late():\n    from ..s01_identity.student.models import Student",
    ],
)
def test_the_check_catches_each_way_of_crossing(tmp_path: Path, line: str):
    module = tmp_path / "modules" / "s02_schools"
    module.mkdir(parents=True)
    (module / "service.py").write_text(line)

    assert len(violations_in(tmp_path)) == 1


def test_a_modules_own_models_and_the_shared_code_are_allowed(tmp_path: Path):
    module = tmp_path / "modules" / "s02_schools" / "seat"
    module.mkdir(parents=True)
    (module / "service.py").write_text(
        "from .models import Seat\nfrom ..ledger import LEDGER\nfrom ...common.ledger import declare_ledger\n"
        "from ...s01_identity.student.service import read_student\n"
    )

    assert violations_in(tmp_path) == []


def test_there_are_sixteen_modules_and_each_names_its_schema():
    packages = sorted(path.parent.name for path in SRC.glob("modules/s[0-9][0-9]_*/__init__.py"))

    assert packages == list(MODULE_SCHEMAS)
    assert len(packages) == 16
    for name in packages:
        assert importlib.import_module(f"src.modules.{name}").SCHEMA == name


def test_every_table_lives_in_the_schema_of_the_module_that_declares_it():
    import_models()

    assert {table.schema for table in Base.metadata.tables.values()} <= set(MODULE_SCHEMAS)
    for mapper in Base.registry.mappers:
        boundary = _boundary_in(tuple(mapper.class_.__module__.split(".")))
        assert boundary is not None, mapper.class_
        assert mapper.local_table.schema == boundary[0]


def test_study_acts_are_written_by_one_function():
    """``s08_practice.activity`` alone knows the table, and writes to it once."""
    naming = {path.relative_to(SRC).as_posix() for path in SRC.glob("**/*.py") if "StudentActivity" in path.read_text()}
    activity = (SRC / "modules/s08_practice/activity.py").read_text()

    assert naming == {"modules/s08_practice/activity.py", "modules/s08_practice/models.py"}
    assert activity.count("insert(StudentActivity)") == 1
