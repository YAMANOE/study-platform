# Skeleton base candidates · tested 2026-12-28

Workspace: Python 3.14 (uv), Node 22 + bun, PostgreSQL 16.16 local, Redis local. No Docker daemon.

## A · fastapi/full-stack-fastapi-template (MIT, last commit 2026-12-21, commit 7578e89)
- Stack: FastAPI, SQLModel, Alembic, psycopg 3, React 19, Vite 8, Tailwind 4, TanStack Router/Query, TypeScript 6.
- Backend: `uv sync`, `alembic upgrade head`, `pytest tests` -> 58 passed in 10.8 s against local PostgreSQL.
- Frontend: `bun install` (437 packages), `bun run build` -> built in 1.3 s.
- Boot: health-check 200, web page 200.
- Manual login with the default superuser returned 400 after the test run. Cause not found yet (login tests pass).
- Shape: one `app/models.py`, one `crud.py`, routes folder. No module boundaries, no queue, no outbox, no RTL.

## B · benavlabs/FastAPI-boilerplate "Fastro" (MIT, last commit 2026-10-25, commit 2d0ca1a)
- Stack: FastAPI, SQLAlchemy 2.0 async, asyncpg, Redis, taskiq (Redis or RabbitMQ), server-side sessions + CSRF, RBAC, rate limit, API keys, admin.
- Shape: `src/modules/<name>/` vertical slices (models, routes, schemas, service, permissions per module), `src/infrastructure/`, `src/interfaces/`.
- Tests: `uv sync --all-packages --all-extras`, `pytest tests` -> 1035 passed, 747 skipped in 84 s. The skipped ones are integration tests that need Docker (testcontainers).
- Boot against local PostgreSQL: /docs 200, 40 routes, 10 tables created.
- Ships no Alembic revisions (first migration is ours to generate). No frontend. No outbox.

## C · darkweid/fastapi-template (MIT, last commit 2026-12-24, commit 871fa3c)
- Read only, NOT run. The install-and-test step was blocked by the session's auto mode.
- Shape from reading: `src/<domain>/` modules, `src/core/outbox/` (dispatcher, models, repositories, tasks), `src/event_log/`, taskiq worker, backup and deploy infra, Python 3.14.
- Unknown: whether its tests pass here, how widely it is used.

## Not tested for any of them
Docker compose flows, deployment, load, Safari, Arabic/RTL in the frontend, mobile.
