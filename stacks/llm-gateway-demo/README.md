# llm-gateway-demo

A small, public-safe LLM serving stack: an OpenAI-compatible **open-model server** behind an
OpenAI-compatible **gateway**. It is a test input for deployment and incident-triage drills, and
contains no secrets.

| Service   | What it runs | Port | Exposure |
|-----------|--------------|------|----------|
| `gateway` | LiteLLM proxy 1.112.2 (PyPI, in `python:3.12-slim-bookworm`) | 4000 | **Public entry point** |
| `model`   | llama.cpp server `server-b13004`, CPU-only, with the fine-tuned `qwen-finance-ft` model (Qwen2.5-1.5B-Instruct + LoRA, GGUF Q4_K_M) baked in | 8080 | Private: gateway only, API key required |

There is no database, cache or queue. Both images are multi-arch (linux/amd64 and linux/arm64).

```
client --HTTP :4000--> gateway (LiteLLM) --HTTP :8080/v1 + LOCAL_API_KEY--> model (llama.cpp)
                              \--(optional)--> hosted OpenAI-compatible API (HOSTED_*)
                              \--(AWS)--> Amazon Bedrock (nova-micro, nova-pro, qwen3-32b) via the task role
```

This directory is the source of truth for the deployment: `infra-pilot deploy llm-gateway-demo --repo stacks/llm-gateway-demo`
(spec and Terraform in `deployments/llm-gateway-demo/`).

## Security

| Control | Where |
|---------|-------|
| Gateway clients need `LITELLM_MASTER_KEY`. It is LiteLLM's **admin** key, so it is used for dev and demos only. **Known limitation:** scoped virtual keys (`/key/generate`) need a Postgres database (`DATABASE_URL`) in LiteLLM 1.112.2, which this stack does not run, so there is no separate client key. Production adds the database, issues virtual keys to clients and keeps the master key for administration | `gateway/litellm-config.yaml` |
| Compensating controls for the shared key: the local port is published on `127.0.0.1:4000` only; CORS allows only `LITELLM_CORS_ORIGINS` (default `http://localhost:4000`; LiteLLM allows `*` when unset); the deployed listener is restricted to allowed IPs | compose, `gateway/Dockerfile`, deployment |
| The model server requires its own API key (`LLAMA_API_KEY`, a generated secret). The gateway sends it as `LOCAL_API_KEY`, and requests without it get HTTP 401. `/health` stays open for health checks | `model/Dockerfile`, compose, deployment secrets |
| On AWS the model has its own security group: port 8080 only from the gateway's security group, and outbound HTTPS only (image pull and logs) | `deployments/llm-gateway-demo/terraform/main.tf` |
| Prompts and completions are never logged (`turn_off_message_logging: true`) | `gateway/litellm-config.yaml` |
| Per-model limits: `rpm`/`tpm` (HTTP 429 over the limit), `max_parallel_requests`, and an output-token cap (`model_info.max_tokens_cap`, enforced by `gateway/max_tokens_cap.py`, because `litellm_params.max_tokens` is only a default that clients can override) | `gateway/litellm-config.yaml` |
| No Swagger, ReDoc or admin UI (`NO_DOCS`, `NO_REDOC`, `DISABLE_ADMIN_UI`). `/` returns `LiteLLM: RUNNING` | `gateway/Dockerfile` |
| Both containers run as non-root (uid 10001) with a read-only root filesystem (the gateway gets a writable `/tmp`), all capabilities dropped and `no-new-privileges` | Dockerfiles, compose, ECS task definitions |
| The model file must match the sha256 committed in `model/Dockerfile` (`MODEL_SHA256`) and its sidecar. Otherwise the build fails | `model/Dockerfile` |
| llama.cpp web UI and `/slots` are off. Each request is bounded by its slot context (2048 / 4 slots = 512 tokens) | `model/Dockerfile` |

## Model aliases

| Alias | Routes to |
|-------|-----------|
| `finance-local` | Always the in-stack model (`http://model:8080/v1`) |
| `hosted` | Optional hosted OpenAI-compatible endpoint (`HOSTED_API_BASE`, `HOSTED_API_KEY`, `HOSTED_MODEL`). Falls back to `finance-local` |
| `finance` | The app-facing alias. It follows `LLM_PRIMARY_ROUTE` and falls back to `finance-local` on failure |

`LLM_PRIMARY_ROUTE` (`local` or `hosted`) picks the primary route for `finance`. The same image
switches routes when you change only that one variable. `gateway/entrypoint.sh` maps it to
`PRIMARY_*` values, and `gateway/litellm-config.yaml` reads those through `os.environ/` references.
If you set `hosted` but have not configured `HOSTED_*`, the gateway prints a warning and requests
fall back to `finance-local`. The response header `x-litellm-attempted-fallbacks: 1` shows when this
happens. Any other value stops the gateway with exit code 64.

## Run locally

Requirements: Docker with Compose v2, about 3 GB of free disk and about 2 GB of free RAM.

```sh
export LITELLM_MASTER_KEY="sk-$(openssl rand -hex 32)"   # required, see below
export MODEL_API_KEY="$(openssl rand -hex 24)"            # required: model server API key
docker compose up --build -d
docker compose ps            # wait until both services show (healthy)
```

`model/model.gguf` (about 990 MB, git-ignored) is written by `llmops/pipeline/publish_model.py`. The
build checks it against the sha256 pinned in `model/Dockerfile`. After the build, the stack starts with no
internet access.

### Example request

```sh
curl -s http://localhost:4000/v1/chat/completions \
  -H "Authorization: Bearer $LITELLM_MASTER_KEY" \
  -H "Content-Type: application/json" \
  -d '{"model":"finance-local","messages":[{"role":"user","content":"In one sentence, what is a balance sheet?"}],"max_tokens":80}'
```

Other useful calls:

```sh
curl -s http://localhost:4000/health/liveliness                                      # gateway liveness, no auth
curl -s http://localhost:4000/v1/models -H "Authorization: Bearer $LITELLM_MASTER_KEY" # lists finance, finance-local, hosted
docker compose exec model curl -s localhost:8080/health                              # model health, internal only
```

To switch the primary route, use `LLM_PRIMARY_ROUTE=hosted docker compose up -d gateway`.

### Stop and clean up

```sh
docker compose down -v
docker image rm llm-gateway-demo/model:local llm-gateway-demo/gateway:local
```

## Environment variables (names only)

See `.env.example`. Never commit values.

| Name | Service | Required | Purpose |
|------|---------|----------|---------|
| `LITELLM_MASTER_KEY` | gateway | **yes** | Client bearer key and LiteLLM admin key (dev/demo only). LiteLLM will not start if it is empty or weak, and the entrypoint exits 78 if it is unset |
| `MODEL_API_KEY` (compose) | both | **yes** | Model server API key: `LLAMA_API_KEY` on the model and `LOCAL_API_KEY` on the gateway. The gateway entrypoint exits 78 without it |
| `LITELLM_CORS_ORIGINS` | gateway | no (default `http://localhost:4000`) | Comma-separated browser origins allowed by CORS. Server-side clients are not affected |
| `MAX_TOKENS_CAP` | gateway | no (default 1024) | Output-token cap for model groups without `model_info.max_tokens_cap` |
| `LLM_PRIMARY_ROUTE` | gateway | no (default `local`) | `local` or `hosted`: the primary route for the `finance` alias |
| `HOSTED_API_BASE` | gateway | no | Base URL of a hosted OpenAI-compatible API |
| `HOSTED_API_KEY` | gateway | no | API key for the hosted route (secret) |
| `HOSTED_MODEL` | gateway | no | LiteLLM model string for the hosted route, e.g. `openai/<model-id>` |
| `LOCAL_API_BASE` | gateway | no (default `http://model:8080/v1`) | URL of the model service |
| `LLAMA_ARG_*` | model | no | llama.cpp server settings. The image sets defaults: ctx 2048, 4 parallel slots, port 8080, no web UI, no `/slots`, offline |

Mounted file: `./gateway/litellm-config.yaml` is mounted at `/app/config/litellm-config.yaml` in the
gateway. A copy is also built into the image, so the gateway still runs on platforms without bind
mounts.

## Health checks

- gateway: `GET /health/liveliness` on port 4000 (no auth). `GET /health/readiness` is also available.
- model: `GET /health` on port 8080 returns `{"status":"ok"}` once the model is loaded.

## Measured locally (Apple Silicon, Docker Desktop 29.10, arm64; Week 1 run with the earlier 0.5B base model)

| Metric | Value |
|--------|-------|
| Build, both images, cold cache | ~134 s |
| `model` image | 2.20 GB on disk; ~780 MB compressed |
| `gateway` image | 1.42 GB on disk; ~320 MB compressed |
| Cold start (`up` to model healthy / gateway live) | ~6 s / ~9 s |
| First chat completion | ~11.5 s after `up` (2.8 s request) |
| Warm chat completion (~45 tokens out) | 1.1-1.4 s |
| Idle memory | model ~360 MiB, gateway ~410 MiB |

Compose limits are 2 CPU / 1.5 GiB for `model` and 1 CPU / 1 GiB for `gateway`.
On AWS Fargate the cold start (task start to first token / first healthy target) is measured with
`make llmops-cold-start` (`llmops/pipeline/cold_start.py`); see `docs/LLMOPS-BLUEPRINT.md` §4 "Cold start".

## Licences

- **Model:** `qwen-finance-ft`, a LoRA fine-tune of [Qwen/Qwen2.5-1.5B-Instruct](https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct)
  (Apache-2.0) on `zeroshot/twitter-financial-news-sentiment` (MIT), merged and quantised to GGUF Q4_K_M
  (see `model/model-card.json`). It is a demo sentiment classifier. Do not rely on it for real finance work.
- **llama.cpp** (`ghcr.io/ggml-org/llama.cpp:server-b13004`): MIT.
- **LiteLLM** (`litellm==1.112.2` from PyPI): MIT for the open-source core. The `enterprise/`
  features are under a separate commercial licence and are not used here.
- **Python base image** (`python:3.12-slim-bookworm`): PSF licence for Python. Debian packages are
  under their own licences.
