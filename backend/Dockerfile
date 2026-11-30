# One image, two commands: `api` (the default) and `worker`.

# --- Build: install dependencies and the project into /app/.venv ---------------
FROM python:3.14-slim AS build
COPY --from=ghcr.io/astral-sh/uv:0.13.12 /uv /uvx /bin/

ENV UV_NO_DEV=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=0

WORKDIR /app

# Dependencies first. This layer is rebuilt only when the lockfile changes.
RUN --mount=type=cache,target=/root/.cache/uv \
    --mount=type=bind,source=uv.lock,target=uv.lock \
    --mount=type=bind,source=pyproject.toml,target=pyproject.toml \
    uv sync --frozen --no-install-project --no-editable

# Then the project itself, installed as a normal (non-editable) package.
COPY pyproject.toml uv.lock ./
COPY src ./src
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --locked --no-editable

# --- Run: only the virtual environment, no build tools, no source tree ---------
FROM python:3.14-slim

RUN useradd --create-home app
USER app
WORKDIR /app

COPY --from=build --chown=app:app /app/.venv /app/.venv

# PYTHONUNBUFFERED: print logs and trace spans at once. Without it Python
# holds them in a buffer when the output is not a terminal, and
# `docker compose logs` stays empty.
# API_HOST: listen on all interfaces. Inside a container, 127.0.0.1 is
# unreachable from outside.
ENV PATH="/app/.venv/bin:$PATH" \
    PYTHONUNBUFFERED=1 \
    API_HOST=0.0.0.0

EXPOSE 8000
CMD ["api"]
