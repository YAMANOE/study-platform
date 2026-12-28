# Platform backend

One FastAPI program, one PostgreSQL database, sixteen modules with one schema each (D200, D250).
Only S01 (identity) has code; the others are empty packages with their schema created.

## Run

From this folder, with PostgreSQL and Redis on localhost and a database named `platform`:

```
uv sync --all-extras
POSTGRES_DB=platform uv run alembic upgrade head
POSTGRES_DB=platform SESSION_SECURE_COOKIES=false uv run uvicorn src.interfaces.main:app
```

The delivery of events needs two more processes: `uv run taskiq worker src.infrastructure.taskiq.worker:default_broker`
and `uv run taskiq scheduler src.infrastructure.taskiq.scheduler:scheduler`. Every variable is in `../.env.example`.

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
