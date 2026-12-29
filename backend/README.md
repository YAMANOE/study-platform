# Platform backend

One FastAPI program, one PostgreSQL database, sixteen modules with one schema each (D200, D250).
S01 (identity), S04 (plans and entitlements), S05 (library) and S08 (practice and MathLab) have tables and routes. S06 (content preparation) holds the page record and the code of
`../tools`. The others are empty packages with their schema created.

## Run

From this folder, with PostgreSQL and Redis on localhost and a database named `platform`:

```
uv sync --all-extras
POSTGRES_DB=platform uv run alembic upgrade head
POSTGRES_DB=platform SESSION_SECURE_COOKIES=false uv run uvicorn src.interfaces.main:app
```

The delivery of events needs two more processes: `uv run taskiq worker src.infrastructure.taskiq.worker:default_broker`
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

## Give a student a plan

`uv run python scripts/grant_plan.py STUDENT basic --by STAFF` (`docs/api-entitlements.md`, section 8). Without a plan and consent only the trial lesson opens.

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
