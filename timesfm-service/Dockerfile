# TimesFM forecasting service (CPU-only PyTorch).
FROM python:3.12.16-slim

COPY --from=ghcr.io/astral-sh/uv:0.13.0 /uv /usr/local/bin/uv

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    HF_HOME=/data/hf

WORKDIR /app

# Dependencies first, so code changes don't reinstall torch.
COPY pyproject.toml uv.lock .python-version ./
RUN uv sync --frozen --no-dev --no-install-project

COPY app ./app

# Non-root user; /data/hf holds the downloaded checkpoint (mounted as a volume).
RUN useradd --create-home --uid 1000 app \
    && mkdir -p /data/hf \
    && chown -R app:app /data /app
USER app

EXPOSE 8001
CMD ["/app/.venv/bin/uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8001"]
