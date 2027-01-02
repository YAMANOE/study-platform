# One image for the API, the worker, the scheduler and the migrations: compose.yml gives each its
# command. Adapted from Fastro (see THIRD_PARTY_NOTICES.md). Build context: this folder.
FROM python:3.14-slim AS dependencies

COPY --from=ghcr.io/astral-sh/uv:0.9.9 /uv /usr/local/bin/uv
WORKDIR /app
COPY pyproject.toml uv.lock ./
# Compiled here: PYTHONDONTWRITEBYTECODE below would have every start compile all the libraries again.
RUN uv sync --locked --no-dev --no-python-downloads --compile-bytecode

FROM python:3.14-slim

RUN groupadd --system appuser && useradd --system --create-home --gid appuser appuser
# Made here so the volume mounted on it (compose.yml) starts out writable by appuser.
RUN install -d -o appuser -g appuser /data/library
WORKDIR /app
COPY --from=dependencies /app/.venv ./.venv
COPY src ./src
COPY migrations ./migrations
COPY scripts ./scripts
COPY alembic.ini ./
ENV PATH=/app/.venv/bin:$PATH PYTHONPATH=/app PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1

USER appuser
EXPOSE 8000
CMD ["uvicorn", "src.interfaces.main:app", "--host", "0.0.0.0", "--port", "8000"]
