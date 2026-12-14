# syntax=docker/dockerfile:1.7
# LiteLLM proxy (OpenAI-compatible gateway) installed from PyPI into a slim Python image.
# Smaller than the official ghcr.io/berriai/litellm image (~730 MB compressed for arm64).
ARG PYTHON_IMAGE=python:3.12-slim-bookworm@sha256:44cf1793efa7c7a476bb0f2cff81443f4a072c90c1cb127e2924933daa3e8c64

FROM ${PYTHON_IMAGE} AS build
# litellm[proxy]==1.112.2 and every transitive dependency, pinned with sha256 hashes (requirements.in
# -> requirements.lock.txt). --require-hashes fails the build on any unpinned or tampered package;
# --only-binary keeps it to prebuilt wheels (no setup.py runs at build time).
COPY requirements.lock.txt /tmp/requirements.lock.txt
RUN python -m venv /opt/venv \
 && /opt/venv/bin/pip install --no-cache-dir --disable-pip-version-check \
      --require-hashes --only-binary :all: -r /tmp/requirements.lock.txt

FROM ${PYTHON_IMAGE}
RUN useradd --system --uid 10001 --home /app litellm \
 && mkdir -p /app/config /app/hooks && chown litellm /app /app/config
COPY --from=build /opt/venv /opt/venv
COPY --chmod=755 entrypoint.sh /app/entrypoint.sh
# Output-token cap hook, outside /app/config (infra-pilot replaces that directory with the config volume).
COPY --chmod=0444 max_tokens_cap.py /app/hooks/
# Default config baked in; docker-compose mounts the repo copy over it.
COPY litellm-config.yaml /app/config/litellm-config.yaml

# NO_DOCS / NO_REDOC / DISABLE_ADMIN_UI: no Swagger, ReDoc or admin UI on the public listener
# (the API needs none of them; health checks use /health/liveliness).
# LITELLM_CORS_ORIGINS: explicit browser origins (LiteLLM 1.112.2 allows "*" when unset). Clients are
# server-side (curl, SDKs, benchmarks), which CORS does not affect; override with a comma-separated list.
ENV PATH=/opt/venv/bin:$PATH \
    PYTHONPATH=/app/hooks \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    LITELLM_LOCAL_MODEL_COST_MAP=True \
    LITELLM_TELEMETRY=False \
    NO_DOCS=True \
    NO_REDOC=True \
    DISABLE_ADMIN_UI=True \
    LITELLM_CORS_ORIGINS=http://localhost:4000 \
    LLM_PRIMARY_ROUTE=local

USER litellm
WORKDIR /app
EXPOSE 4000

HEALTHCHECK --interval=10s --timeout=3s --start-period=30s --retries=6 \
    CMD python -c "import urllib.request,sys; urllib.request.urlopen('http://localhost:4000/health/liveliness', timeout=2)" || exit 1

ENTRYPOINT ["/app/entrypoint.sh"]
