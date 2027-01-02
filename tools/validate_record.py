"""Check page record files: `python tools/validate_record.py FILE_OR_FOLDER...`. Exit code 1 if any is not valid."""

import argparse
import sys
from pathlib import Path

from pydantic import ValidationError

import _paths  # noqa: F401  (makes `src` importable)
from src.modules.s06_content_prep.page_record import PageRecord


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("paths", nargs="+", type=Path)
    args = parser.parse_args()
    files = [f for p in args.paths for f in (sorted(p.glob("*.json")) if p.is_dir() else [p])]
    bad = 0
    for file in files:
        try:
            PageRecord.model_validate_json(file.read_text(encoding="utf-8"))
        except (ValidationError, OSError, UnicodeDecodeError) as error:
            bad += 1
            print(f"NOT VALID {file}")
            if isinstance(error, ValidationError):
                for item in error.errors(include_input=False)[:20]:
                    print(f"  {'.'.join(str(p) for p in item['loc'])}: {item['msg']}")
            else:
                print(f"  {type(error).__name__}")
    print(f"{len(files) - bad} of {len(files)} valid")
    sys.exit(1 if bad or not files else 0)


if __name__ == "__main__":
    main()
