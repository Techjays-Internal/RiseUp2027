# telltale-models: decision model service (M05). CPU only, ONNX Runtime, no torch.
# Build context is the repo root (see deploy/docker-compose.yml); model files are mounted
# read-only at /artifacts and selected through models.decision config (env below).
FROM python:3.12-slim

RUN pip install --no-cache-dir uv==0.9.*
WORKDIR /app
COPY core /app/core
COPY models/pyproject.toml /app/models/pyproject.toml
COPY models/src /app/models/src
RUN uv pip install --system --no-cache ./core ./models

RUN useradd --create-home --uid 10001 telltale
USER telltale
ENV TELLTALE__MODELS__DECISION__URL=http://0.0.0.0:8090 \
    TELLTALE__MODELS__DECISION__ADAPTER_PATH=/artifacts/current \
    TELLTALE__MODELS__DECISION__INTERIM_PATH=/artifacts/interim/protectai-deberta-v3-injection-v2 \
    TELLTALE__MODELS__DECISION__DEVICE=cpu
EXPOSE 8090
HEALTHCHECK --interval=10s --timeout=3s --start-period=60s --retries=5 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8090/v1/health', timeout=2)"
CMD ["python", "-m", "telltale_models", "serve"]
