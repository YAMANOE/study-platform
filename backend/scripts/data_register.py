"""Check the register of data ownership, and write the page people read from it.

Run it from ``backend/``:

    uv run python scripts/data_register.py            writes docs/data-register.md
    uv run python scripts/data_register.py --check    writes nothing, and fails when the page is not up to date

The register is ``backend/data_register.toml``: one card for every table and for every store outside the database
(28-Data.md, D208 and D209). It needs no database: the tables are read from the models.
"""

import argparse
import re
import sys
import tomllib
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

backend_dir = Path(__file__).resolve().parent.parent
sys.path.append(str(backend_dir))

from sqlalchemy import MetaData  # noqa: E402

from src.infrastructure.database.registry import import_models  # noqa: E402
from src.infrastructure.database.schemas import MODULE_SCHEMAS  # noqa: E402
from src.infrastructure.database.session import Base  # noqa: E402

REGISTER = backend_dir / "data_register.toml"
PAGE = backend_dir.parent / "docs" / "data-register.md"

DOMAINS = {
    "إنتاج المحتوى": "Production of content",
    "التعلّم": "Learning",
    "التشغيل": "Operation",
}
"""The three domains of 28.1. Each approved word of the documents, and how the page says it in English."""

APPROVED: dict[str, dict[str, str]] = {
    "domain": DOMAINS,
    "purpose_class": {
        "مصدر وإنتاج": "source and production",
        "محتوى منشور": "published content",
        "تعلّم وتقييم": "learning and assessment",
        "حساب ومدرسة وصلاحيات": "account, school and permissions",
        "تواصل ودعم": "messages and support",
        "مالية واشتراكات": "finance and subscriptions",
        "تشغيل وجودة وتدقيق": "operation, quality and audit",
    },
    "nature": {
        "أصلية": "original",
        "قابلة لإعادة البناء": "a copy that can be rebuilt",
    },
    "sensitivity": {
        "عام": "public",
        "مقيّد بحق وصول": "restricted by a right of access",
        "خاص بصاحبه وبالمخوّلين لغرض محدد": "private to its owner and to those authorised for a named purpose",
        "شديد التقييد بتفويض خاص": "highly restricted, by special authorisation",
    },
    "loss": {
        "لا يجوز فقده بعد التأكيد": "may not be lost once confirmed",
        "يمكن إعادة بنائه": "can be rebuilt",
    },
    "outage": {
        "يمنع المهمة": "blocks the task",
        "يسمح ببديل": "allows a substitute",
        "يقبل الانتظار": "can wait",
    },
}
"""The values 28.1 and 28.2 approve. ``tests/unit/data_register`` looks for each of them in 28-Data.md itself."""

MAY_BE_OPEN = {"loss", "outage"}
"""The classifications a card may leave open. The others every card has to answer."""

FIELDS = (
    "domain",
    "purpose",
    "purpose_class",
    "other_uses",
    "owner",
    "readers",
    "writers",
    "source",
    "relations",
    "nature",
    "version",
    "correction",
    "sensitivity",
    "loss",
    "rebuilt_from",
    "outage",
    "keep",
    "delete",
    "withdraw",
)
"""What 28.1 and 28.2 ask of every kind of information. A store has ``where`` besides."""

VERSION_COLUMNS = {"version", "revision", "sequence", "client_sequence"}
OPEN = re.compile(r"^open \(D\d+(, D\d+)*\): \S")
NONE = "none"


def read_register(path: Path = REGISTER) -> dict[str, Any]:
    return tomllib.loads(path.read_text(encoding="utf-8"))


def model_metadata() -> MetaData:
    """Every table the models declare."""
    import_models()

    return Base.metadata


def is_open(value: object) -> bool:
    return isinstance(value, str) and OPEN.match(value) is not None


def problems_in(register: Mapping[str, Any], metadata: MetaData) -> list[str]:
    """What is wrong with the register, one line for each. Nothing when it is right."""
    cards, stores = register.get("table", {}), register.get("store", {})
    tables = metadata.tables
    found = [f"{name}: the table has no card in {REGISTER.name}" for name in sorted(set(tables) - set(cards))]
    found += [f"{name}: the card names a table that no model declares" for name in sorted(set(cards) - set(tables))]

    known = set(cards) | set(stores)
    for name, card in cards.items():
        found += [f"{name}: {what}" for what in _problems_of(card, FIELDS, known)]
        if name in tables:
            found += [f"{name}: {what}" for what in _problems_with_the_table(card, tables[name])]
    for name, card in stores.items():
        found += [f"{name}: {what}" for what in _problems_of(card, ("where", *FIELDS), known)]
    found += _problems_of_the_missing(register.get("missing", []))

    return found


def _problems_of(card: Mapping[str, Any], fields: Sequence[str], known: set[str]) -> list[str]:
    found = [f"it lacks {field}" for field in fields if field not in card]
    found += [f"{field} is not a field of a card" for field in card if field not in fields]
    for field, value in card.items():
        if field == "relations":
            if not isinstance(value, list):
                found.append("relations is not a list")
            else:
                found += [f"relations names {one}, which has no card" for one in value if one not in known]
        elif not isinstance(value, str) or not value.strip():
            found.append(f"{field} is empty")
        elif value.lower().startswith("open") and not is_open(value):
            found.append(f"{field} is open without saying which decision settles it and why")
        elif field in APPROVED and value not in APPROVED[field] and not (field in MAY_BE_OPEN and is_open(value)):
            found.append(f"{field} is {value!r}, which 28-Data.md does not approve")

    rebuilt = card.get("loss") == "يمكن إعادة بنائه"
    if rebuilt == (card.get("rebuilt_from") == NONE):
        found.append("rebuilt_from has to name the original when it can be rebuilt, and only then")
    if card.get("nature") == "قابلة لإعادة البناء" and not rebuilt:
        found.append("a copy that can be rebuilt has a loss that says otherwise")
    owner = card.get("owner")
    if owner is not None and owner not in MODULE_SCHEMAS and not is_open(owner):
        found.append(f"owner is {owner!r}, which is no module")

    return found


def _problems_with_the_table(card: Mapping[str, Any], table: Any) -> list[str]:
    found = []
    if card.get("owner") != table.schema:
        found.append(f"owner is not {table.schema}, whose schema the table is in (D250)")

    named = set(re.findall(r"`(\w+)`", str(card.get("version", ""))))
    columns = {column.name for column in table.columns}
    found += [f"version names the column {one}, which the table does not have" for one in sorted(named - columns)]
    found += [f"version does not mention the column {one}" for one in sorted((VERSION_COLUMNS & columns) - named)]

    pointed_at = {key.column.table.fullname for key in table.foreign_keys} - {table.fullname}
    related = card.get("relations", [])
    found += [f"relations lacks {one}, which a foreign key points at" for one in sorted(pointed_at) if one not in related]

    return found


def _problems_of_the_missing(entries: Sequence[Mapping[str, Any]]) -> list[str]:
    found = []
    for entry in entries:
        name = entry.get("kind", "a kind without a name")
        if set(entry) != {"kind", "module", "decisions"} or not entry["decisions"]:
            found.append(f"missing, {name}: it needs kind, module and decisions, and nothing else")
        elif entry["module"] not in MODULE_SCHEMAS:
            found.append(f"missing, {name}: {entry['module']!r} is no module")

    return found


# --- the page ---------------------------------------------------------------------------------------------------------

INTRODUCTION = """\
# Register of data ownership

Written by `backend/scripts/data_register.py` from `backend/data_register.toml`. Do not edit this page: change the
register and run the script.

Every table, and every store outside the database, has a card. A card says what the information is for, who owns the
approved copy, who reads and changes it, where it comes from, and what happens when it is corrected, lost, deleted or
withdrawn. The questions are those of [28-Data](plan/28-Data.md), sections 28.1 (D208) and 28.2 (D209).

- **Open** means that the documents do not decide it yet. The number is the decision that has to settle it.
- The documents approve the scale: seven purposes, four levels of sensitivity, and the effect of loss and of an outage.
  They place five examples on it. **Every other placing on this page is a proposal for the owners to review.**
- "Readers" and "Writers" say what the program allows today. Whoever holds the database password can read and change
  everything: all modules use one database account.
"""


def _cell(text: str) -> str:
    return text.replace("|", "\\|").replace("\n", " ")


def _say(value: str) -> str:
    """A field as the page shows it."""
    return re.sub(r"^open \(([^)]*)\): (.*)$", r"**Open** (\1): \2", value, flags=re.DOTALL)


def _classified(field: str, value: str) -> str:
    return _say(value) if is_open(value) else f"{APPROVED[field][value]} ({value})"


def _card(name: str, card: Mapping[str, Any]) -> list[str]:
    uses = "" if card["other_uses"] == NONE else f" Other uses: {card['other_uses']}"
    rebuilt = "" if card["rebuilt_from"] == NONE else f". From: {card['rebuilt_from']}"
    rows = [
        ("Purpose", f"{card['purpose']}{uses}"),
        ("Kind of purpose", _classified("purpose_class", card["purpose_class"])),
        *([("Where", card["where"])] if "where" in card else []),
        ("Owner", _say(card["owner"])),
        ("Readers", _say(card["readers"])),
        ("Writers", _say(card["writers"])),
        ("Source", _say(card["source"])),
        ("Relations", ", ".join(f"`{one}`" for one in card["relations"]) or NONE),
        ("Original or copy", _classified("nature", card["nature"])),
        ("Version", _say(card["version"])),
        ("When corrected", _say(card["correction"])),
        ("Sensitivity", _classified("sensitivity", card["sensitivity"])),
        ("If lost", f"{_classified('loss', card['loss'])}{rebuilt}"),
        ("If it is down", _classified("outage", card["outage"])),
        ("Kept", _say(card["keep"])),
        ("Deleted", _say(card["delete"])),
        ("Withdrawn", _say(card["withdraw"])),
    ]

    return [f"#### `{name}`", "", "| | |", "|---|---|", *(f"| {title} | {_cell(text)} |" for title, text in rows), ""]


def render(register: Mapping[str, Any]) -> str:
    """The page, from a register that has no problems."""
    tables, stores, missing = register["table"], register["store"], register["missing"]

    def count_open(field: str) -> str:
        return " | ".join(str(sum(is_open(card[field]) for card in cards.values())) for cards in (tables, stores))

    lines = [
        INTRODUCTION,
        "## In short",
        "",
        "| | Tables | Stores outside the module tables |",
        "|---|---|---|",
        f"| With a card | {len(tables)} | {len(stores)} |",
        f"| How long to keep it is open | {count_open('keep')} |",
        f"| How to delete it is open | {count_open('delete')} |",
        f"| The effect of losing it is open | {count_open('loss')} |",
        f"| No module is named as its owner | {count_open('owner')} |",
        "",
        f"{len(missing)} kinds of information that the documents name have no table yet. They are listed at the end.",
        "",
    ]
    for domain, english in DOMAINS.items():
        lines += [f"## {english} ({domain})", ""]
        for title, cards in (("Tables", tables), ("Stores outside the module tables", stores)):
            of_this = {name: card for name, card in cards.items() if card["domain"] == domain}
            if of_this:
                lines += [f"### {english}: {title.lower()}", ""]
            for name, card in of_this.items():
                lines += _card(name, card)
    lines += [
        "## Named in the documents, with no table yet",
        "",
        "| Kind of information | Module that will own it | Decisions |",
        "|---|---|---|",
        *(f"| {_cell(one['kind'])} | `{one['module']}` | {', '.join(one['decisions'])} |" for one in missing),
    ]

    return "\n".join(lines) + "\n"


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Check the register of data ownership and write its page.")
    parser.add_argument("--check", action="store_true", help="write nothing, and fail when the page is not up to date")
    check = parser.parse_args(argv).check

    register = read_register()
    problems = problems_in(register, model_metadata())
    if problems:
        print("\n".join(problems), file=sys.stderr)
        return 1

    page = render(register)
    if check:
        if not PAGE.is_file() or PAGE.read_text(encoding="utf-8") != page:
            print(f"{PAGE} is not up to date: run python scripts/data_register.py", file=sys.stderr)
            return 1
        return 0

    PAGE.write_text(page, encoding="utf-8")
    print(f"{PAGE}: {len(register['table'])} tables, {len(register['store'])} stores.")

    return 0


if __name__ == "__main__":
    sys.exit(main())
