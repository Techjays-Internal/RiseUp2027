# BOS Week 2 — LLMOps (local-only)

An open model served behind a gateway, a LoRA fine-tune on a public finance
dataset, and a cost/latency comparison against a hosted model — all running
on a laptop, no cloud account, no GPU (`CLAUDE.md` section 0: LOCAL ONLY).

**Week 1 was explicitly skipped this session.** Where Week 2 expects the
Week 1 BOS environment, this project substitutes a local Docker (via Colima)
stack instead. See `WRITEUP.md` for what that means and what's not covered.

**Terraform is not used anywhere in this repo this week**, per a security
hold (HCSEC-2026-64) — see `DECISIONS.md`. Docker Compose is the
"infrastructure as code" for this week's serving stack.

## What's in here

```
serving/      Ollama + LiteLLM gateway + fine-tuned model server + Prometheus + Grafana, all as code
finetuning/   Data pipeline, LoRA fine-tune, evaluation (base vs fine-tuned vs hosted)
benchmark/    Load test, cost model, table generation
evidence/     Committed raw results, logs, tables, dashboard snapshot
```

## Prerequisites

- macOS/Linux with [Homebrew](https://brew.sh)
- [Colima](https://github.com/abiquo/colima) + Docker CLI:
  `brew install colima docker docker-compose`
- Python 3.12: `brew install python@3.12`
- ~3 GB free disk (base model + fine-tuned model + Docker images), no GPU needed
- No cloud account required. Optional: a `GEMINI_API_KEY` if you want the
  hosted-model comparison to make a real call instead of using published
  pricing only (see "Hosted model comparison" below).

## One-time setup

```bash
cp .env.example .env               # edit LITELLM_MASTER_KEY, GRAFANA_ADMIN_PASSWORD; add GEMINI_API_KEY if you have one
colima start --cpu 2 --memory 4 --disk 20

/opt/homebrew/bin/python3.12 -m venv finetuning/.venv
source finetuning/.venv/bin/activate
pip install --extra-index-url https://download.pytorch.org/whl/cpu -r finetuning/requirements.txt
```

The same `finetuning/.venv` is reused by the `benchmark/` scripts (they need
`pyyaml`, already in that venv) — no second venv needed.

## Bring the serving stack up / down

```bash
./serving/scripts/up.sh          # builds + starts ollama, finetuned-server, gateway, prometheus, grafana
./serving/scripts/healthcheck.sh # smoke-tests every service + sends one real request to each model
./serving/scripts/down.sh        # stop everything (add --purge to also wipe downloaded model weights)
```

`up.sh` pulls the base model (`qwen2.5:0.5b`) into Ollama automatically. The
fine-tuned model needs `finetuning/output/manifest.json` and
`finetuning/output/merged_model/` to exist first — run the fine-tuning
pipeline below before `up.sh`, or `finetuned-server` will fail its health
check with a clear error telling you to run `train.py` first.

Once up:

| Service | URL | Notes |
|---|---|---|
| Gateway (what callers use) | http://localhost:4000 | `Authorization: Bearer $LITELLM_MASTER_KEY`, OpenAI-compatible `/v1/chat/completions` |
| Grafana dashboard | http://localhost:3000 | admin / `$GRAFANA_ADMIN_PASSWORD` |
| Prometheus | http://localhost:9090 | raw metrics + recording rules |
| Ollama (direct, debug only) | http://localhost:11434 | |
| Fine-tuned server (direct, debug only) | http://localhost:8001 | |

Capacity planned for: this is a single-laptop demo gateway, sized for the
load test in `benchmark/` (a handful of concurrent requests), not production
traffic — see `DECISIONS.md` and the "limits" section of `WRITEUP.md`.

## How BOS would call this

Both models are reachable the same way through the gateway: pick a
`model` name (`bos-base-qwen` or `bos-finetuned-finance-v1`), send an
OpenAI-style chat-completions request. The Brain currently speaks the
Gemini API format, not OpenAI's — see `DECISIONS.md` "How the BOS Brain
would call our gateway" for the recommended integration point (not
implemented here; the Brain's source isn't in this repo).

## Fine-tuning pipeline

```bash
source finetuning/.venv/bin/activate
python finetuning/download_data.py   # Financial PhraseBank, AllAgree subset -- licence + source recorded in finetuning/data/DATA_CARD.json
python finetuning/prepare_data.py    # dedupe, quality filter, stratified train/held-out split (held out BEFORE training)
python finetuning/train.py           # real LoRA fine-tune, CPU, Qwen2.5-0.5B-Instruct -- see finetuning/config.yaml
```

Output: `finetuning/output/manifest.json` (versioned artifact: `version`,
base model, hyperparameters, SHA-256 of the merged model and the adapter —
see `DECISIONS.md` "Fine-tuned model artifact versioning"),
`finetuning/output/merged_model/` (what gets served), and
`finetuning/output/training_log.txt`.

Dataset licence: **CC BY-NC-SA 3.0 (non-commercial)** — fine for this
exercise, but BOS could not ship this exact fine-tune commercially without
contacting the original authors. Full licence text is in
`finetuning/data/DATA_CARD.json`.

## Evaluation and benchmark

```bash
./serving/scripts/up.sh && ./serving/scripts/healthcheck.sh   # stack must be up first
./benchmark/run_benchmark.sh
```

This runs, in order: `finetuning/evaluate.py` (accuracy of base vs
fine-tuned vs hosted on the same held-out set), `benchmark/load_test.py`
(p50/p95 latency + throughput under a stated load, per model),
`benchmark/cost_model.py` (cost per request, method documented in the
script's own docstring), and `benchmark/make_tables.py` (combines
everything into `evidence/benchmark_summary.md`, `.csv`, `.json`).

**Hosted model comparison:** no `GEMINI_API_KEY` was available this
session. `evaluate.py` and `cost_model.py` both check for one automatically
— with a key, they make a real Gemini call and report measured
accuracy/latency; without one (the case here), hosted quality/latency are
reported as **"not measured"**, never invented, and hosted cost is computed
from Gemini's published per-token pricing instead (source URL + date
recorded in `benchmark/cost_model.py` and `DECISIONS.md`). See
`evidence/eval_table.md` and `evidence/cost_table.md` for the actual output.

**Measured results (this run, see `evidence/` for raw data — all three
models actually measured, including a real Gemini API call):**

| | Base (Qwen2.5-0.5B, self-hosted) | Fine-tuned (+LoRA, self-hosted) | Hosted (Gemini 2.5 Flash-Lite) |
|---|---|---|---|
| Accuracy (held-out) | 46.2% (39 ex.) | 89.7% (39 ex.) | 92.0% (25 ex., rate-limit-capped subset of the same 39) |
| p50 latency @ concurrency 4 | 1.02s | 5.03s | 0.76s (sequential, not load-tested) |
| Error rate @ concurrency 4 | 0% | 18.75% (see below) | 0% (0 of 25 calls failed) |
| Cost/request | $0.0000025 (modeled) | $0.0000174 (modeled) | $0.0000061 (measured tokens x published pricing) |

The fine-tune took the open model from 46.2% to 89.7% accuracy — a real
result from a 3.6-minute CPU LoRA run — but it did **not** surpass the
hosted model's 92.0%, and the comparison isn't even perfectly apples-to-apples
(different, overlapping sample sizes — see `WRITEUP.md` "honest limits").
The clearer, unambiguous finding is reliability: the unoptimized
FastAPI+transformers wrapper serving the fine-tune had an 18.75% error rate
and one container restart under concurrent load, while both Ollama (base)
and the real Gemini API had zero errors. See `WRITEUP.md` for the full
recommendation and this test's stated limits.

## Dashboard (cost + latency, as code)

`serving/grafana/dashboards/cost_latency.json` (provisioned automatically,
no click-ops) shows p50/p95 latency, request rate, error rate, spend/minute,
and token throughput per model, fed by `serving/prometheus/alert_rules.yml`
recording rules. Two alert rules are provisioned
(`serving/grafana/provisioning/alerting/rules.yaml`): p95 latency > 2s, and
hosted spend > $0.05/min. The alert contact point is a local webhook
stand-in (no real Slack/PagerDuty on a laptop) — see
`serving/grafana/provisioning/alerting/contactpoints.yaml`. A static
snapshot of the dashboard is committed to `evidence/` since a live Grafana
instance can't be checked by someone without this machine.

## Teardown

```bash
./serving/scripts/down.sh --purge   # stop containers and delete downloaded model weights / metrics data
colima stop                         # stop the VM itself if you're done with Docker entirely
```

Nothing here used a GPU or any cloud spend to tear down.
