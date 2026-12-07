# Telltale LiteLLM proxy (M02, DECISIONS.md M02-Q1): our own slim image built from the
# workspace. LiteLLM and every dependency are pinned by uv.lock; the Telltale callback and
# cassette upstream are installed as the telltale_proxy package (imports telltale_core).
# Build context: repository root. `docker compose -f deploy/docker-compose.yml build litellm-proxy`
FROM python:3.12-slim

COPY --from=ghcr.io/astral-sh/uv:0.8.24 /uv /usr/local/bin/uv

ENV UV_LINK_MODE=copy \
    UV_COMPILE_BYTECODE=1 \
    UV_PYTHON_DOWNLOADS=never \
    UV_PROJECT_ENVIRONMENT=/opt/venv \
    PATH=/opt/venv/bin:$PATH \
    TELLTALE_FIXTURES=/app/fixtures \
    LITELLM_LOCAL_MODEL_COST_MAP=True

WORKDIR /app
COPY . /app
RUN uv sync --frozen --no-dev --package telltale-proxy \
    && useradd --create-home --uid 10001 telltale \
    && mkdir -p /app/fixtures/scenarios && chown -R telltale /app/fixtures

USER telltale
EXPOSE 4000
HEALTHCHECK --interval=5s --timeout=3s --start-period=30s --retries=10 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:4000/health/liveliness', timeout=2)"

CMD ["python", "-m", "telltale_proxy", "serve", "--host", "0.0.0.0", "--port", "4000"]
