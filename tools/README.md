# Book tools

Command-line stages that turn textbook pages into page records (S06 content preparation). The code they call is in
`backend/src/modules/s06_content_prep/`.

Book files and everything made from them stay **outside the repository**. The tools refuse to write inside it.

## One folder per reader

Every tool takes `--work DIR`, the folder it reads from and writes to. Without it the tools use `BOOKS_OUT`, or else the shared
folder `/home/claude/work/books/out`. Readers who work at the same time each have a folder of their own, and bring only their
finished pages to the shared one:

    python tools/extract_pages.py BOOK.pdf --pages 41-75 --work readers/BOOK-041-075
    …                                                       (stages 2 to 7 with the same --work)
    python tools/publish_pages.py BOOK 41-75 --work readers/BOOK-041-075

`publish_pages.py` first checks every page (all files there, record valid and equal to what the notes give, overlay not older than
the record) and copies nothing if one fails. A page belongs to the reader who published it first (`owners.json`); it is
overwritten by someone else only with `--replace`. Pages that were there before owners were kept belong to nobody, so they
need `--replace` too. Then it rebuilds the shared `overlays/index.html` and updates `checks/*.json` from what is there. Do not run
`make_overlays.py` or `check_records.py` on the shared folder while others work there.

## Environment

Python 3.11 or later, in its own environment (the backend's environment does not have the PDF libraries):

    uv venv /path/outside/the/repository/.venv
    uv pip install --python /path/outside/the/repository/.venv/bin/python -r tools/pyproject.toml --extra dev

Run every command from the root of the repository with that Python. `pdfplumber` (MIT) and `pypdfium2` (Apache/BSD) are used
instead of PyMuPDF, whose AGPL licence needs a decision before it can run in a commercial product.

## Stages

| Stage | Command | Writes |
|---|---|---|
| 1. Raw extraction | `python tools/extract_pages.py BOOK.pdf --pages 103-120` (`--no-images`: raw files only) | `pages/*.png`, `raw/*.json` |
| Look at the raw lines | `python tools/list_segments.py BOOK 104` | nothing |
| 2. Reading, by notes | write `notes/BOOK-p104.txt`, then `python tools/compile_notes.py BOOK 103-120 --reader NAME` | `records/*.json` |
| 3. Validity | `python tools/validate_record.py FILE_OR_FOLDER` (exit code 1 if not valid) | nothing |
| 4. Measured checks | `python tools/check_records.py --show [--only BOOK:103-120]` | `checks/records.json` |
| 5. Solved examples | `python tools/check_answers.py [--only BOOK:103-120] [--show] [--cases CASES.json]` | `checks/answers.json` |
| 6. Overlays | `python tools/make_overlays.py BOOK 103-120` | `overlays/*.png`, `overlays/index.html` |
| 7. Second reading | `compile_notes.py … --notes notes_second --records records_second`, then `python tools/compare_readings.py --second records_second` | `records_second/*.json` |
| 8. Publish | `python tools/publish_pages.py BOOK 103-120 --work DIR` | the shared folders |
| 9. The whole book | `python tools/check_book.py [BOOK]` (exit code 1 if there are findings) | `checks/book.json` |
| Schema | `python tools/export_schema.py` (`--check` compares only) | `tools/page_record.schema.json` |

The notes format is described at the top of `annotation.py`. A reader names text lines and drawings; the positions come from the
PDF. A box judged by eye (`~x0,y0,x1,y1`) is stored as `position_source: estimated` and drawn in pink on the overlay.

**Line numbers belong to one extraction.** A page that is extracted again with a newer extractor can have other line numbers,
and then its old notes no longer fit. Compile old notes only with the raw file they were written for.

## What is printed besides plain symbols

| On the page | In the notes and the record |
|---|---|
| Terms struck out when they cancel | `\cancel{x+3}` on every struck term |
| Bold vector | `\boldsymbol{a}` (slanted), `\mathbf{v}` (upright) |
| Half-arrow, a vector | `\overrightharpoon{AB}`; over one letter `\overset{\rightharpoonup}{\mathbf{v}}` |
| Full arrow, a ray in these books | `\overrightarrow{AB}` |
| `Arg` | `\operatorname{Arg}(z)` (`\text{Arg}` is read too) |
| An answer that the book itself shows as wrong (crossed out, or under «خطأ») | option `wrong=yes`; stored as `shown_as_wrong` on the element and all its parts |

The commands a record may use are in `latex_commands.py`; each was rendered with the KaTeX version of the web app. A command that is
not there is reported and does not stop a check. `shown_as_wrong` is written only when it is true, so older records keep their hash.

## What the checks do and do not show

- The overlap of a box with its own words is true by construction. It cannot find a wrong anchor or a wrong font height. Only the
  overlays can: look at them.
- The text layer is evidence, not truth. It loses letters. A difference means "look at the page", not "the record is wrong".
- Text that the page does not show (clipped away, outside the sheet, invisible mode, transparent, the colour of its ground) is left
  out by the extractor and counted in `hidden_glyphs`. Text under a picture is not found.
- `foreign` lines (words of another element inside a box) are normal where a figure stands beside a text.
- `check_records.py` also reports Hijri and Gregorian years that are printed together and do not overlap, Latin words that no
  element holds, and parts of one figure whose boxes are almost the same. It does not judge whether a date is historically right.
- `check_answers.py` says of each line `holds`, `does not hold` or `cannot check` with the reason. It compares a line with what the
  statement gives, by numbers, not by proof. When one digit or sign was changed in a line that holds, 86 of 100 changes were
  found; some that were missed leave the line true, others were accepted wrongly. So `holds` is good evidence and not a proof,
  and a sentence is judged only by the relations in it. Vectors, sets, and rules about any two functions are not followed.
- `check_book.py` finds what does not fit together. A finding can also be a fact of the book, such as a cover without a number.

## Reader for the Gemini API

`GeminiPageReader` in `reader.py` is **UNTESTED AGAINST THE REAL API**. Only the request it builds and the reading of a
hand-written fake answer are tested. It has no default model name.

## Tests

They use synthetic pages only, never the books:

    cd backend
    PYTHONDONTWRITEBYTECODE=1 python -m pytest -p no:cacheprovider --noconftest -c ../tools/pyproject.toml --rootdir . tests/unit/s06_content_prep
