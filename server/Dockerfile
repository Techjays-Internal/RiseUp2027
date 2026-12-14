# telltale-server (M09): one process with ingest, sensor workers, REST API, SSE and the built
# dashboard (server/static, when present). Build context is the repo root
# (deploy/docker-compose.yml). Packages are installed editable so core's SQL/API specs
# resolve next to the sources. Storage lives on the /data volume.
FROM python:3.12-slim

RUN pip install --no-cache-dir uv==0.9.*
WORKDIR /app
COPY core /app/core
COPY sensors /app/sensors
COPY models/pyproject.toml /app/models/pyproject.toml
COPY models/src /app/models/src
COPY server /app/server
RUN uv pip install --system --no-cache -e ./core -e ./sensors -e ./models -e ./server

RUN useradd --create-home --uid 10001 telltale && mkdir -p /data /app/reports \
    && chown telltale /data /app/reports
USER telltale
ENV TELLTALE__SERVER__HOST=0.0.0.0 \
    TELLTALE__SERVER__PORT=8080 \
    TELLTALE__SERVER__STATIC_DIR=/app/server/static \
    TELLTALE__SERVER__REPORTS_DIR=/app/reports \
    TELLTALE__STORAGE__URL=/data/telltale.duckdb \
    TELLTALE__MODELS__DECISION__URL=http://telltale-models:8090
VOLUME ["/data"]
EXPOSE 8080
HEALTHCHECK --interval=10s --timeout=3s --start-period=20s --retries=5 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8080/api/health', timeout=2)"
CMD ["python", "-m", "telltale_server.app"]
