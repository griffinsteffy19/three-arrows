# syntax=docker/dockerfile:1
# Two targets: `prod` (the default, last stage - what release.py pushes) has
# runtime deps only; `dev` adds pytest/ruff (docker-compose.override.yml).
# .dockerignore keeps local data, secrets and caches out of both.

FROM python:3.13-slim AS base

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

RUN apt-get update \
    && apt-get install -y --no-install-recommends libpq5 \
    && rm -rf /var/lib/apt/lists/*

RUN groupadd --gid 1000 app && useradd --uid 1000 --gid app --create-home app

COPY requirements.txt ./
# BuildKit cache mount: a requirements change re-downloads only what changed.
RUN --mount=type=cache,target=/root/.cache/pip pip install -r requirements.txt

COPY --chmod=755 docker/entrypoint.sh /entrypoint.sh
RUN mkdir -p /app/huey /app/queue /app/staticfiles \
    && chown app:app /app /app/huey /app/queue /app/staticfiles

ENTRYPOINT ["/entrypoint.sh"]
CMD ["gunicorn", "config.wsgi:application", "--bind", "0.0.0.0:8000", "--worker-class", "gthread", "--workers", "2", "--threads", "4"]


FROM base AS dev
COPY requirements-dev.txt ./
RUN --mount=type=cache,target=/root/.cache/pip pip install -r requirements-dev.txt
# --chown on the COPY, not a later `chown -R` (which copied every file into
# a second layer).
COPY --chown=app:app . .
USER app


FROM base AS prod
COPY --chown=app:app . .
USER app
