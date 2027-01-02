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
instead of PyMuPDF, whose AGPL licence needs a decision before it can run in a commercial product. `pint` (BSD-3-Clause) knows
the sizes of units for `check_answers.py`, and `numpy` (BSD-3-Clause) groups the strokes of a drawing. The backend needs neither.

## Stages

| Stage | Command | Writes |
|---|---|---|
| 0. Intake of a whole new book | `python tools/intake_book.py BOOK.pdf` (same for every book; a sheet already done is skipped) | `intake/BOOK/pages/*.png` without the draft stamp, `intake/BOOK/raw/*.json`, `intake/BOOK/intake.json` (sheets, stamp, missing page numbers, hidden text, sheets with no text, the book's entry from its file name) |
| 1. Raw extraction | `python tools/extract_pages.py BOOK.pdf --pages 103-120` (`--no-images`: raw files only) | `pages/*.png`, `raw/*.json` |
| Look at the raw lines | `python tools/list_segments.py BOOK 104` | nothing |
| Pictures again, without the draft stamp | `python tools/redraw_pictures.py BOOK.pdf [--pages 103-120] [--keep-stamp]` (without `--pages`: the pictures already there) | `pages/*.png` only |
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

Pages are extracted and written one by one. A page with 43,000 strokes takes about 20 seconds; 53 pages of such a book stayed
below 450 MB.

**Line numbers belong to one extraction.** A page that is extracted again with a newer extractor can have other line numbers,
and then its old notes no longer fit. Compile old notes only with the raw file they were written for.

## The ministry's draft stamp

Thirteen of the seventeen book files carry «قيد الإعداد والمراجعة» (history: «نسخة قيد الإعداد») in large slanted letters over
every page. Its words were never in the raw page (`RawPage.watermark`). Since 30 Dec 2026 the picture leaves it out too
(`s06_content_prep/stamp.py`): an object goes only when it holds nothing but large slanted text whose words are those of a
known stamp. The book file is never changed. `--keep-stamp` draws the page as the file holds it. A new wording is added
to `STAMPS`. Overlays drawn before that date still show the stamp until they are drawn again.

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
  statement gives, by numbers, not by proof. In 800 lines of mathematics with one number changed, 668 became `does not hold`, 92
  `cannot check`, and 40 still held: 15 of these are still true, 24 have the change in a part of a sentence that states no
  relation, and one was accepted wrongly. So `holds` is good evidence and not a proof, and a sentence is judged only by the
  relations in it. Vectors, sets, and rules about any two functions are not followed.
- Units: see the next section.
- `check_book.py` finds what does not fit together. A finding can also be a fact of the book, such as a cover without a number.

## Physics and chemistry in `check_answers.py`

A line that prints a unit, and every line of an example whose statement ties a letter to a quantity (`$m=20\text{ kg}$`, in the
text or in `givens`), is followed with units by `quantity_lines.py`.

- `holds` needs the number and the unit to agree with something else: the letters, the units on the line, or the given quantities
  whose numbers the line repeats (`28` for `28 cm`). When only the number agrees, the answer is `cannot check`.
- Units are converted. Different dimensions, `kg` for `g`, and `J` for `W` are `does not hold`. Two different substances
  (`mol P_4` and `mol O_2`) are `cannot check`, because the ratio of the equation is not read. So is `20 °C` beside `20 K`.
- A law (`$Q=mc\Delta T$`) is taken from the book: the line with the law alone is `cannot check`, and the lines after it are
  compared with it. The tool does not know whether the law is the right one.
- One printed number that ends a line may be rounded to its last place, powers of ten included. A side with several numbers may
  not. A number that was not given or printed before makes the line `cannot check`.
- `ΔT` is read as `T_f-T_i`, and `c` as the only `c_…` that is given. What was read this way never makes a line `does not hold`.
- Chemical equations are not balanced here. Units that are not in `_NAMES` of `quantity_units.py` are `cannot check`.
- `check_answers.py` proves nothing about a value read from a figure, or about a line in words.

## Reader for the Gemini API

`GeminiPageReader` in `reader.py` is **UNTESTED AGAINST THE REAL API**. Only the request it builds and the reading of a
hand-written fake answer are tested. It has no default model name.

## Tests

They use synthetic pages only, never the books:

    cd backend
    PYTHONDONTWRITEBYTECODE=1 python -m pytest -p no:cacheprovider --noconftest -c ../tools/pyproject.toml --rootdir . tests/unit/s06_content_prep
