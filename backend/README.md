# Platform backend

One FastAPI program, one PostgreSQL database, sixteen modules with one schema each (D200, D250).
S01 (identity), S04 (plans and entitlements), S05 (library), S08 (practice and MathLab), S09 (exams) and S11 (learning progress) have tables and routes. S06 (content preparation) holds the page record and the code of
`../tools`, and S07 (quality) the form of an approved exam. The others are empty packages with their schema created.

## Run

From this folder, with PostgreSQL and Redis on localhost and a database named `platform`:

```
uv sync --all-extras
POSTGRES_DB=platform uv run alembic upgrade head
POSTGRES_DB=platform SESSION_SECURE_COOKIES=false uv run uvicorn src.interfaces.main:app
```

The delivery of events, and the submission of exams whose time ended while nobody was there, need two more processes: `uv run taskiq worker src.infrastructure.taskiq.worker:default_broker`
and `uv run taskiq scheduler src.infrastructure.taskiq.scheduler:scheduler`. Every variable is in `../.env.example`.

## Load book pages

```
POSTGRES_DB=platform uv run python -m src.modules.s05_library.load --records DIR --pages DIR --book-meta FILE [--solutions FILE] [--hints FILE]
```

`FILE` is a JSON list, one object per book: `id`, `title`, `kind` (`student_book` or `workbook`), `grade`, `semester`,
`page_count`, `source_file_hash` (SHA-256 of the PDF) and, once known, `curriculum_version`. Page images are copied to
`LIBRARY_STORAGE_DIR`, by default `data/library` at the root of the repository, which git ignores. Loading the same files
again changes nothing. A changed page replaces the old one, gets the next version number and is unreviewed again. One bad file
stops the whole load. `--solutions` takes a JSON object from question id to its solution (`docs/api-practice.md`, section 4);
a solution whose content changed replaces the old one and gets the next version number. `--hints` takes a JSON object from question id to its two hints, with the same rules (section 5 there). This stands in for the approved release of S07, which does not exist yet.

`"trial_lesson": PAGE` on a book marks its subject's trial lesson (`docs/api-library.md`).

## Make the lighter page images

```
POSTGRES_DB=platform uv run python -m src.modules.s05_library.versions --jobs 2
```

Run it after each load, with the settings of the API. It makes the versions that are missing under `LIBRARY_STORAGE_DIR/versions`, from the
originals, which it never changes. The folder can be deleted and made again. Until a version is there, its page is served as the original.
`LIBRARY_PAGE_IMAGES` says which are made and served (`docs/api-library.md`, the image).

## Work out where each page opens

```
POSTGRES_DB=platform uv run python -m src.modules.s05_library.layouts --jobs 2
```

Run it after each load too. It reads each page's picture and writes where the page may open for its buttons under
`LIBRARY_STORAGE_DIR/layouts` (`docs/api-library.md`, `layout`). Measured: about 0.4 seconds a page. The folder can be deleted and made again.
A page without one has it made when it is first read, so the API needs to be able to write there; where it cannot, it works it out each time.

## Load an exam

`POSTGRES_DB=platform uv run python -m src.modules.s09_exams.load --exam FILE [--unreviewed]` (`docs/api-exams.md`, section 9). A question no teacher approved stops the load unless `--unreviewed` is given, which is for local use.

After a crash, `scripts/exam_fault.py open --from TIME --reason ... --by ...` **before** the API and the worker start again: it stops the clock of every running exam until `close` (section 4 there).

## Give a student a plan

`uv run python scripts/grant_plan.py STUDENT basic --by STAFF` (`docs/api-entitlements.md`, section 8). Without a plan and consent only the trial lesson opens.

## Sign up on a development machine

Nothing is sent. The code of `docs/api-auth.md` (sign-up, step 2) is in the API's log, on the line that starts with `DEVELOPMENT ONLY`, and in the table `s01_identity.development_message`.
A real provider is one class in `src/modules/s01_identity/contact/senders.py`. The worker and the scheduler delete, every hour, the sign-ups nobody finished.

## Test

```
TEST_POSTGRES_URL=postgresql://postgres:postgres@127.0.0.1:5432 uv run pytest tests -n 6
```

The suite creates databases of its own on that server and drops them. Without the variable it starts a
container, and where there is no Docker either, the tests that need a database are skipped.

## Add code to a module

- `src/modules/sNN_name/` holds its models, service and routes. Models set `{"schema": SCHEMA}`.
- Never import another module's `models` or `ledger`; `tests/unit/boundaries` fails if you do. Call its service, or receive its event.
- A module that writes declares its tables once: `LEDGER = declare_ledger(SCHEMA)` in `ledger.py`, listed in `src/wiring/events.py`.
- Change a record and call `record_event` in the same transaction. Receive with `handle_once`. Wrap each modifying request in `run_once`.
- Mount routes in `src/wiring/app.py`, then `uv run alembic revision --autogenerate -m "..."` against a migrated database.
