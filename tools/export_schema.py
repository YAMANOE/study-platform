"""Write the JSON Schema of a page record to tools/page_record.schema.json (`--check` only compares)."""

import argparse
import json
import sys
from pathlib import Path

import _paths  # noqa: F401  (makes `src` importable)

from src.modules.s06_content_prep.page_record import page_record_json_schema

TARGET = Path(__file__).with_name("page_record.schema.json")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    text = json.dumps(page_record_json_schema(), ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    if args.check:
        sys.exit(0 if TARGET.exists() and TARGET.read_text(encoding="utf-8") == text else "the schema file is out of date")
    TARGET.write_text(text, encoding="utf-8")
    print(TARGET)


if __name__ == "__main__":
    main()
