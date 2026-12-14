# syntax=docker/dockerfile:1.7
# OpenAI-compatible model server: llama.cpp server (CPU-only, multi-arch amd64/arm64) with the
# Week 2 fine-tuned finance model baked in, so the container starts without internet and every
# model version is an immutable image (rollback = previous task definition revision).
#
# The model file is produced by the Infra Pilot pipeline (llmops/pipeline/publish_model.sh), which
# copies the winning Q4_K_M GGUF here as model.gguf together with model.gguf.sha256.
FROM ghcr.io/ggml-org/llama.cpp:server-b13004@sha256:6b0fd6310fcc703a1a28159848a4c34f4342b739c0bbe3d6ad681ed9b561faca

# Expected sha256 of the released model, committed with this Dockerfile: the build fails unless
# model.gguf AND its sidecar match it, so a swapped model and sidecar pair cannot be baked in.
# A new release updates this value in a reviewed change (or passes --build-arg MODEL_SHA256=...).
ARG MODEL_SHA256=ec5b76b31370fc5cac66fd2c1b1e5b59f564109cd0af7244a1af17501a274248

# Owned by root and read-only for everyone: the server user can read but never change the model.
# --chmod sets the mode in the COPY layer itself, so the ~1 GB model is not copied into a second
# layer by a later chmod.
COPY --chmod=0444 model.gguf model.gguf.sha256 model-card.json /models/
RUN cd /models \
 && chmod 0555 /models \
 && sha256sum -c model.gguf.sha256 \
 && echo "${MODEL_SHA256}  model.gguf" | sha256sum -c - \
 && groupadd --system --gid 10001 llama \
 && useradd --system --uid 10001 --gid 10001 --no-create-home --shell /usr/sbin/nologin llama

# llama-server reads LLAMA_ARG_* environment variables. LLAMA_API_KEY (the model server's API
# key) is not set here: it comes from the secret store at run time, and requests without it get
# HTTP 401 (/health stays open for health checks). The web UI and the /slots endpoint are off.
# Each request is bounded by its slot's context (CTX_SIZE / N_PARALLEL = 512 tokens with prompt);
# the gateway also caps max_tokens per model group.
ENV LLAMA_ARG_MODEL=/models/model.gguf \
    LLAMA_ARG_ALIAS=qwen-finance-ft \
    LLAMA_ARG_HOST=0.0.0.0 \
    LLAMA_ARG_PORT=8080 \
    LLAMA_ARG_CTX_SIZE=2048 \
    LLAMA_ARG_N_PARALLEL=4 \
    LLAMA_ARG_N_GPU_LAYERS=0 \
    LLAMA_ARG_JINJA=1 \
    LLAMA_ARG_UI=0 \
    LLAMA_ARG_ENDPOINT_SLOTS=0 \
    LLAMA_ARG_OFFLINE=1

# Non-root; the model files are read-only and the server writes nothing, so it also runs with a
# read-only root filesystem.
USER 10001:10001
EXPOSE 8080

HEALTHCHECK --interval=10s --timeout=3s --start-period=30s --retries=6 \
    CMD curl -fsS http://localhost:8080/health || exit 1
