FROM python:3.13-slim AS builder
ENV UV_LINK_MODE=copy \
    UV_PROJECT_ENVIRONMENT=/venv
WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends curl build-essential \
    && rm -rf /var/lib/apt/lists/* \
    && curl -LsSf https://astral.sh/uv/install.sh | sh \
    && ln -s /root/.local/bin/uv /usr/local/bin/uv

COPY pyproject.toml uv.lock ./
RUN --mount=type=cache,target=/root/.cache uv sync --locked --no-install-project --group local --group test

COPY . .
RUN --mount=type=cache,target=/root/.cache uv sync --locked --group local --group test

FROM python:3.13-slim AS runtime-base
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    VIRTUAL_ENV="/venv" \
    PATH="/venv/bin:/root/.local/bin:$PATH"
WORKDIR /app

COPY --from=builder /root/.local/bin/uv /usr/local/bin/uv
COPY --from=builder /venv /venv
COPY --from=builder /app /app
RUN chmod +x \
        /app/compose/local/celery_start.sh \
        /app/compose/local/entrypoint.sh \
        /app/compose/production/entrypoint.sh \
    && /venv/bin/celery --version \
    && /venv/bin/gunicorn --version

FROM runtime-base AS local-admin-runtime
RUN apt-get update \
    && apt-get install -y --no-install-recommends nodejs npm \
    && rm -rf /var/lib/apt/lists/* \
    && node --version \
    && npm --version

FROM runtime-base AS runtime
