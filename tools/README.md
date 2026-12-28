# Book tools

Command-line stages that turn textbook pages into page records (S06 content preparation). The code they call is in
`backend/src/modules/s06_content_prep/`.

Book files and everything made from them stay **outside the repository**. The tools refuse to write inside it. The output
folder is `/home/claude/work/books/out`; set `BOOKS_OUT` to use another one.

## Environment

Python 3.11 or later, in its own environment (the backend's environment does not have the PDF libraries):

    uv venv /path/outside/the/repository/.venv
    uv pip install --python /path/outside/the/repository/.venv/bin/python -r tools/pyproject.toml --extra dev

Run every command from the root of the repository with that Python. `pdfplumber` (MIT) and `pypdfium2` (Apache/BSD) are used
instead of PyMuPDF, whose AGPL licence needs a decision before it can run in a commercial product.

## Stages

| Stage | Command | Writes |
|---|---|---|
| 1. Raw extraction | `python tools/extract_pages.py BOOK.pdf --pages 103-120` | `pages/*.png`, `raw/*.json` |
| Look at the raw lines | `python tools/list_segments.py BOOK 104` | nothing |
| 2. Reading, by notes | write `notes/BOOK-p104.txt`, then `python tools/compile_notes.py BOOK 103-120 --reader NAME` | `records/*.json` |
| 3. Validity | `python tools/validate_record.py FILE_OR_FOLDER` (exit code 1 if not valid) | nothing |
| 4. Measured checks | `python tools/check_records.py --show [--only BOOK:103-120]` | `checks/*.json` |
| 5. Solved examples | `python tools/check_answers.py --cases CASES.json` | nothing |
| 6. Overlays | `python tools/make_overlays.py BOOK 103-120` | `overlays/*.png`, `overlays/index.html` |
| 7. Second reading | `compile_notes.py … --notes notes_second --records records_second`, then `python tools/compare_readings.py --second records_second` | `records_second/*.json` |
| Schema | `python tools/export_schema.py` (`--check` compares only) | `tools/page_record.schema.json` |

The notes format is described at the top of `annotation.py`. A reader names text lines and drawings; the positions come from the
PDF. A box judged by eye (`~x0,y0,x1,y1`) is stored as `position_source: estimated`.

## What the checks do not show

- The overlap of a box with its own words is true by construction. It cannot find a wrong anchor or a wrong font height. Only the
  overlays can: look at them.
- The text layer is evidence, not truth. It loses letters and holds text that is not visible on the page. A difference means "look
  at the page", not "the record is wrong".
- `foreign` lines (words of another element inside a box) are normal where a figure stands beside a text.
- `check_answers.py` follows `f(x)`, `f'(x)` and lines that start with `=`. It lists every line that it could not check.

## Reader for the Gemini API

`GeminiPageReader` in `reader.py` is **UNTESTED AGAINST THE REAL API**. Only the request it builds and the reading of a
hand-written fake answer are tested. It has no default model name.

## Tests

They use synthetic pages only, never the books:

    cd backend
    PYTHONDONTWRITEBYTECODE=1 python -m pytest -p no:cacheprovider --noconftest -c ../tools/pyproject.toml --rootdir . tests/unit/s06_content_prep
