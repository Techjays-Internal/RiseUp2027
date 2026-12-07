# BOS LLM serving: Week 2 (LLMOps)

RiseUp 2027 DevOps, Week 2: **open models on our own infrastructure.** An open model (Qwen2.5-7B-Instruct)
runs on one GPU host in the sandbox account behind a gateway (LiteLLM) that BOS can call, a fine-tuned
version is trained on a public finance dataset (banking77, customer-intent routing), and the base,
fine-tuned and hosted (Gemini) models are compared on the same held-out set for quality, latency and cost.

Standalone: nothing here is copied from the Week 1 reference repo (`RiseUp2027/`, the lead's Week 1 submission); see DECISIONS.md D36.

## What it builds

```
 laptop ──(SSM only, no open ports)──►  GPU host  g5.xlarge, 1x A10G 24 GB, own VPC
                                         ├─ vLLM        Qwen2.5-7B-Instruct as "base", LoRA adapter as "ft"
                                         ├─ LiteLLM     gateway: virtual keys, rate limits, budgets, health,
                                         │              OpenAI and Gemini-format routes, "gemini" → Google
                                         ├─ Postgres    gateway keys and spend
                                         ├─ Prometheus  scrapes vLLM + gateway; alert rules
                                         └─ Grafana     cost and latency dashboard (provisioned from files)
 S3 (bootstrap)  Terraform state · code bundles · adapters · raw results · SSM command logs
```

| Task | Model | Data | Metric |
|---|---|---|---|
| Route a customer message to one of 77 banking intents (the closest public analogue to the Brain triaging customer mail) | Qwen/Qwen2.5-7B-Instruct, rev `a09a354`, Apache-2.0 | banking77, authors' repo at commit `57ec275`, CC-BY-4.0: 8,992 train / 1,000 val / 3,080 test (held out, fixed before training) | Accuracy and macro-F1; p50/p95 latency; cost per 1,000 requests |

## Prerequisites

- Offline checks: Python 3.10+, Terraform 1.11+, optionally Docker and checkov. No cloud account, no GPU.
- Cloud steps: AWS CLI v2, `jq`, `make`, bash (Git Bash on Windows), the Session Manager plugin (tunnels
  only), and a named AWS profile for the **sandbox** account. Never the `default` profile.

## Run the checks (fresh clone, no cloud, no GPU)

```
make check     # terraform fmt + validate (both stacks), unit tests, compose config, checkov
make data      # re-download banking77 at the pinned commit; data/checks.json hashes must not change
make report    # results/raw/ -> results/summary.csv and results/TABLES.md
```

`make check` expects checkov to report 6 failures; each one is a row in `EXCEPTIONS.md`.

## Create the environment

```
cp config.env.example config.env    # profile Riseup_2026_bootcamp, account ID, region, alert email
cp .env.example .env                # GEMINI_API_KEY (and HF_TOKEN if ever needed)
make quota                          # need 4+ vCPU of G instances; prints the increase command if not

make bootstrap-plan                 # one time: state + artifacts buckets
make apply STACK=bootstrap PLAN=<id printed above> APPROVED_BY=<you>
make plan                           # the GPU host; read evidence/plans/<id>.plan.txt and .review.txt
make apply STACK=gpu PLAN=<id> APPROVED_BY=<you>
make secrets                        # .env -> SSM SecureString under /bos-llm/
```

Every apply takes the exact plan file a person read, and logs who approved it and the plan's hash in
`evidence/approvals/`.

## Serve, train, measure

```
make serve          # vLLM + gateway + Prometheus + Grafana; waits for health (first start ~10-15 min)
make keys           # gateway keys: "bench" (measurement) and "brain" (ft only, 60 req/min, $10)
make brain-check    # Gemini-format call with the Brain's key; allowlist and rate limit must hold
make smoke-train    # 20 training steps: proves the pipeline end to end in a few minutes
make train          # full QLoRA run (~1 h); publishes the adapter; vLLM restarts serving it as "ft"
make eval-all       # base, ft and gemini on the full 3,080-row held-out set
make load MODEL=ft C=16 N=800     # latency under a stated load; repeat for base and gemini
make report         # tables from the raw results, committed with them
make tunnel-grafana # http://localhost:3000, dashboard "BOS LLM serving: cost and latency"
```

Each remote command runs through SSM, and its full log lands in `evidence/remote/`. Results come back
to `results/` automatically.

## Run the gateway locally (no GPU)

The gateway half of the stack runs on a laptop with Docker, with the hosted model as the only working
backend. This is how the hosted-model numbers and the gateway checks were produced on 11 Dec, while the
GPU quota was in review (DECISIONS.md D52):

```
cp .env.example .env            # GEMINI_API_KEY
make local-up local-keys        # LiteLLM + Postgres + Prometheus + Grafana on 127.0.0.1
make local-check                # Brain-style key: Gemini route 200, other model 403 on both routes, 429 over the limit
make local-eval-gemini          # full held-out set through the gateway
make local-load-gemini C=8 N=400
make report
make local-down
```

Latency measured this way includes the laptop's internet path to Google; it is not what a host in
us-east-1 would see.

## Tear down

```
make stop                       # stop paying for the GPU, keep the disk (also happens nightly at 22:00 IST)
make destroy-plan               # then: make apply STACK=gpu PLAN=<id> APPROVED_BY=<you>
```

The buckets survive `destroy`, so adapters and results are never lost with the host.

## How BOS would call it

The Brain speaks the Gemini API today (`GOOGLE_GEMINI_BASE_URL`). The gateway serves Google's native
`/v1beta/models/{model}:generateContent` route, so the Brain changes configuration only (DECISIONS.md D45):

```
GOOGLE_GEMINI_BASE_URL=http://<gateway>:4000      # through a private link to the GPU host
GEMINI_API_KEY=<the gateway's "brain" virtual key, not a Google key>
model: ft
```

The Brain's key can reach only `ft`, at 60 requests and 200k tokens per minute, with a $10 budget.
`make brain-check` proves this on both routes.

## Capacity planned

| Item | Figure | Basis |
|---|---|---|
| Model weights in GPU memory | ~15.2 GB | 7.6B parameters in bf16 |
| KV cache available | ~4-5 GB | 24 GB x 0.88 utilisation, less weights and activations |
| KV per token | ~57 KB | 28 layers x 2 x 4 KV heads x 128 dims x 2 bytes |
| Prompt size | ~450 tokens | the 77-label list dominates |
| Concurrent requests before queueing | ~100+ in theory | ~80k tokens of KV ÷ ~470 tokens per request |
| Brain's need | 60 requests/min | the `brain` key's limit |

The load runs on Thursday replace these estimates with measured p50/p95 at stated concurrency.

## Layout

| Path | What it is |
|---|---|
| `infra/bootstrap/` | State and artifacts buckets (versioned, KMS, TLS only, no public access) |
| `infra/gpu/` | VPC, GPU host (no inbound ports), IAM scoped to its own S3 prefix and SSM path, budget, nightly stop, status alarm |
| `serving/` | Compose stack, gateway config, Prometheus rules, Grafana dashboard (generated by `build_dashboard.py`), host scripts |
| `pipeline/` | `data_prep.py`, `prompt.py` (one prompt for every model), `train.py` + `Dockerfile`, `evaluate.py`, `report.py` |
| `data/` | The splits, `checks.json` (hashes) and `CHECKS.md` (duplicates, leakage, label balance) |
| `results/` | `pricing.json`, raw per-request results, training logs, adapter hashes, tables |
| `evidence/` | Plans and reviews, approvals, remote command logs, policy output |
| `scripts/` | Account guard, quota, plan/approve/apply, secrets, remote runner, tunnel, offline checks |
| `DECISIONS.md`, `EXCEPTIONS.md` | Dated decisions D23 onward with status; exceptions E1 onward |

## Status, 11 Dec 2026

| Part | State |
|---|---|
| Code, data, offline checks | Done. `make check` passes; checkov 102 passed, 6 failed, all in `EXCEPTIONS.md` |
| Sandbox access | Done. Profile `Riseup_2026_bootcamp` → account 432288657705, IAM user `riseup-cli` |
| Bootstrap buckets | **Applied** after approval (`evidence/approvals/bootstrap.log`) |
| GPU host | **Blocked**: EC2 GPU quota is 0; increase in AWS manual review (EXCEPTIONS.md E4). Plan ready: `evidence/plans/gpu-plan-20261211T151304Z.*` |
| Gateway, keys, Brain route | **Measured locally**: `results/serving/brain-check-local-*.txt` (PASS) |
| Hosted model (Gemini) | **Measured** on the full held-out set: `results/TABLES.md` |
| Base and fine-tuned models | **Not run** (needs the GPU). Arithmetic and expectations, clearly marked: `results/EXPECTED.md` |
