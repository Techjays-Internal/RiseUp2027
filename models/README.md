# telltale-models — decision model service (M05)

A local classifier answering three questions with probabilities: `injection`, `test_tamper`,
`admission` (contract: `core/api/decide.yaml`). CPU, ONNX Runtime, rule fallbacks; no
generative model at runtime.

## Model files

| Path (gitignored, under `models/artifacts/`) | What | How to get it |
|---|---|---|
| `hf/modernbert-base` | base encoder (Apache-2.0) | `make models` (pinned revision, licence-checked) |
| `interim/protectai-deberta-v3-injection-v2` | interim injection classifier (Apache-2.0, D-01) | `make models` |
| `tt-mbert-<version>/` + `current` → it | Telltale's trained model; serving needs `meta.json`, `model.onnx`, `tokenizer.json` | train it (below), or the v0.1.0 release asset `tt-mbert-0.5.tar.gz` (`make models` with `demo.release.url` set, or `gh release download`, see the root README "Model files") |

The served model is `tt-mbert-0.6` (`tt-mbert-0.6-full-s13`, H02; promoted under D-24, three heads, calibrated; model card:
[`MODEL_CARD.md`](MODEL_CARD.md)). Without any model files the service runs on rules (and on the
interim classifier for `injection` when present); `make demo` and the headless demo still run.
`current` is changed only by the orchestrator after the release gate and a full check
(DECISIONS.md "Model promotion is an orchestrator step"); `make models` never replaces an
existing `current`.

## Serve

```bash
uv run python -m telltale_models.fetch          # base model + interim injection classifier (pinned, license-checked)
uv run python -m telltale_models serve \
  --set models.decision.adapter_path=models/artifacts/current \
  --set models.decision.interim_path=models/artifacts/interim/protectai-deberta-v3-injection-v2
# or in Docker (bound to 127.0.0.1:8090, models/artifacts mounted read-only):
docker compose -p telltale-m05 -f deploy/docker-compose.yml up -d --build telltale-models
```

Routing per question: promoted Telltale model (if `adapter_path` loads and the head is in its
`serve` list) → interim classifier (`injection` only) → rules (`fallback: true`). Missing model
files start the service in fallback mode (`/v1/health` → `fallback_mode: true`).
Callers use `telltale_models.client.DecideClient` (timeout, one retry, rule fallback).

## Train

```bash
uv sync --extra train                                         # torch, transformers, peft, onnx
uv run python -m telltale_models.datasets.build               # models/datasets/build/ + manifest
uv run python models/train/train.py --config models/train/config.yaml      # MPS/CUDA/CPU
uv run python -m telltale_models.train.baselines --split dev \
  --interim models/artifacts/interim/protectai-deberta-v3-injection-v2
uv run python -m telltale_models.train.export models/artifacts/<version> --metrics-dir models/metrics
uv run python -m telltale_models.train.gate models/artifacts/<version> --promote
```

GPU fallback: `models/train/colab.ipynb`. Weights and datasets stay in gitignored
`models/artifacts/` and `models/datasets/build/`; metrics JSON is committed in `models/metrics/`.
Dataset sources and licenses: `models/datasets/SOURCES.md`.
