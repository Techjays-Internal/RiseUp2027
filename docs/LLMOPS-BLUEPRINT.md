# Model-serving blueprint: a fine-tuned open model behind a gateway on AWS

Status: final (8 Dec 2026). Proven live on AWS on 8 Dec (deployed by infra-pilot, load-tested, destroyed).

| Related | |
|---|---|
| Stack source (in this repository) | [`stacks/llm-gateway-demo/`](../stacks/llm-gateway-demo/README.md): gateway and model images, compose file for local runs |
| Fine-tuning pipeline | [`llmops/README.md`](../llmops/README.md) |
| Release gate, model registry, canary, rollback, runbooks | [`docs/LLMOPS-OPERATIONS.md`](LLMOPS-OPERATIONS.md) |
| Method and measured comparison | [`EVALS.md`](../EVALS.md) §4.8, [`llmops/results/`](../llmops/results/) |
| Decisions | [`DECISIONS.md`](../DECISIONS.md), entries of 2026-12-08 · architecture [`ARCHITECTURE.md`](../ARCHITECTURE.md) §6 |
| Plan review of the live deploy | [`docs/plan-reviews/llm-gateway-demo-2026-12-08.md`](plan-reviews/llm-gateway-demo-2026-12-08.md) |
| Agent skills | [`skills/llmops`](../skills/llmops/SKILL.md), [`skills/infra-deploy`](../skills/infra-deploy/SKILL.md), [`skills/infra-triage`](../skills/infra-triage/SKILL.md) |

## 1. What it is
A reusable pattern for serving a small fine-tuned open model next to hosted models, through one
OpenAI-compatible gateway, deployed by infra-pilot with the same gates and human approval as any app.

```
client (operator CIDR) ──HTTP──> ALB ──> gateway (LiteLLM, Fargate ARM) ──> model (llama.cpp, Fargate ARM, CPU)
                                                └──(IAM task role)──> Amazon Bedrock: nova-micro, nova-pro, qwen3-32b
```

| Layer | Choice | Why |
|---|---|---|
| Model | Qwen2.5 Instruct (Apache-2.0), LoRA fine-tuned, merged, GGUF Q4_K_M | Small enough for CPU; 4-bit costs no measurable quality on our test set |
| Model server | llama.cpp server b13004 (pinned image digest), model baked into the image with a sha256 check | Fast CPU inference, OpenAI-compatible API, immutable versions (rollback = previous task definition) |
| Gateway | LiteLLM 1.112.2 | One API for local and hosted models, routing and fallback, cost per request |
| Hosted models | Amazon Bedrock through the gateway's task role | No API keys; least-privilege IAM on three model ARNs |
| Compute | ECS Fargate ARM (Graviton), CPU only | No GPU quota needed; cheap at low traffic |
| Observability | `cloudwatch-alarms` + `cloudwatch-dashboard` modules | Alarms feed `infra-pilot watch` (Week 3 triage); dashboard shows latency, errors, tokens and cost |
| Operations | Week 3 runbooks: restart model, scale gateway, switch to hosted / local, roll back | Bounded, approval-gated actions |

## 2. Fine-tuning pipeline
See `llmops/README.md`: prepare (license, label-mapping and leakage checks) → non-LLM baselines → LoRA
fine-tuning (Mac MLX, or the same job on SageMaker spot) → merge → GGUF f16 + Q4_K_M → score → compare
with hosted models → release gate → publish. One command runs the local part: `make llmops`.

## 3. How to deploy
1. `llmops/pipeline/publish_model.sh <model tag>` copies the chosen GGUF, its sha256 and a model card into
   `stacks/llm-gateway-demo/model/` (only after the release gate in `docs/LLMOPS-OPERATIONS.md` passes).
2. `infra-pilot deploy llm-gateway-demo --repo stacks/llm-gateway-demo` (scan, spec, Terraform from the
   module library, gates, plan review, approval, apply, health checks). Add `--env staging` for staging.
3. `infra-pilot watch llm-gateway-demo` for alert-triggered triage.
4. `infra-pilot destroy llm-gateway-demo` the same day in dev.

## 4. Results (8 Dec 2026; Gemini added 10 Dec)
Quality (`llmops/results/comparison.md`, `EVALS.md` §4.8), live performance (`llmops/results/live-benchmark-hardened.md`),
cost (`llmops/results/cost.md`), dashboard panels (`llmops/results/dashboard-hardened/`, hardened run; `dashboard/` is the first, unhardened run).

| Option | Macro F1 (main test) | p50 latency, 1 at a time (client / in AWS) | Max throughput measured | $ per 1,000 requests |
|---|---|---|---|---|
| **Fine-tuned Qwen2.5-1.5B on Fargate CPU (2 vCPU)** | **0.858** | 1.11 s / 0.62 s | 2.8 req/s per task (CPU 97%) | $0.019 full stack, $0.008 model only, at full load (measured); $0.19 at 10% load (modelled) |
| Nova Micro (Bedrock) | 0.800 | 0.84 s / 0.27 s | 4.8 req/s (gateway limit 600 rpm; 13.7 unlimited) | $0.002 |
| Qwen3-32B (Bedrock) | 0.754 | 0.88 s / 0.33 s | 7.6 req/s (gateway limit; 13.1 unlimited) | $0.012 |
| Nova Pro (Bedrock) | 0.740 | 0.90 s / — | quota 25 req/min | $0.050 |
| Gemini 3.8 Flash (Gemini API, called directly, not through the gateway) | 0.726 | 2.1 s direct from the laptop (thinks before answering) | not load-tested | $0.254 (thinking tokens billed) |

Stack cost: $0.19 per hour full stack (model $0.079, gateway $0.020, ALB $0.031, NAT $0.045, IPv4 $0.015;
AWS Price List, us-east-1), about $138 per month always on. Hardened live run (8 Dec, run 2): 71 resources, 0 blocking findings,
4/4 healthy, 3,151 load-test requests (29 HTTP 429 from the gateway's own rate limits); run 1: 60 resources, 920 requests, 0 errors.

### When to use which
| Situation | Choice |
|---|---|
| Quality on this task matters most, or data must stay in the account | Fine-tuned model (self-hosted) |
| Lowest cost per request at any traffic level | Nova Micro (hosted) |
| Steady traffic above ~1.9 req/s per task (marginal cost: the gateway and load balancer are needed for hosted models too) | Self-hosted beats Qwen3-32B on price (and on quality) |
| Above ~0.4 req/s per task (marginal cost) | Self-hosted beats Nova Pro on price |
| Bursty or low traffic | Hosted (no idle cost), or self-hosted scaled to zero when idle |
| Text unlike the training data | A large hosted model (DeepSeek V3.2 0.654, Gemini 3.8 Flash 0.641, Nova Pro 0.608 vs 0.489 on FiQA) |
| A thinking model (e.g. Gemini 3.8 Flash) for a one-word label | Rarely worth it: thinking tokens are billed as output, so it cost $0.254 per 1,000 requests (5x Nova Pro) at 2.1 s p50 for macro F1 0.726 |

## 5. Fresh-machine quickstart
Tested path: an Apple-silicon Mac (MLX training) with Docker Desktop. Training also runs on SageMaker
(`launch_sagemaker.py`) from any machine with AWS credentials.

| Step | Command | Time / cost |
|---|---|---|
| 1. Tools | Go 1.27, Terraform ≥ 1.10, Docker, AWS CLI, Python 3, the scanners (README "Quick start"); then `make install` | once |
| 2. Pipeline environment | `make llmops-setup` (Python environment with pinned dependencies) | a few minutes |
| 3. Train and score locally | `make llmops` (prepare data → baselines → fine-tune → GGUF → score); or step by step `make llmops-train` | ~8 min training per model on the Mac; free |
| 4. Hosted comparison (needs AWS and Bedrock model access; ask before spending) | `make llmops-hosted` then `make llmops-report` | < $2 |
| 4b. Optional: Gemini (key in GCP Secret Manager or `GEMINI_API_KEY`) | `GEMINI_SECRET_PROJECT=<project> make llmops-hosted-gemini` | < $0.50 |
| 5. Try the stack locally, no cloud | `cd stacks/llm-gateway-demo && export LITELLM_MASTER_KEY=…; docker compose up --build -d` | free |
| 6. Publish the model | `llmops/pipeline/publish_model.sh qwen2.5-1.5b` (after the release gate) | seconds |
| 7. Deploy (human approves) | `infra-pilot deploy llm-gateway-demo --repo stacks/llm-gateway-demo` | ~15 min; $0.19/h while up |
| 8. Measure | from `llmops/pipeline/`: `python bench.py --base-url <gateway>/v1 --api-key-env LITELLM_MASTER_KEY --routes finance-local,nova-micro,qwen3-32b --label <label> --put-metrics`, then `python alb_latency.py --bench <label>` and `python cost.py --bench <label>` | minutes |
| 9. Destroy | `infra-pilot destroy llm-gateway-demo` | same day |

Data, adapters and GGUF files are git-ignored and rebuilt from pinned dataset and model revisions;
results and `data/manifest.json` are committed, so a fresh run can be compared with them.

## 6. Reuse for another dataset or model
| To change | Edit | Keep |
|---|---|---|
| Dataset (another public, licensed classification set) | `llmops/pipeline/prepare.py`: source, pinned revision, label map; `LABELS` and `SYSTEM` prompt in `common.py` | the leakage, duplicate and conflicting-label checks, the label cross-check when a second source exists, the baselines |
| Metric | `common.py` (one place, used by every model) | macro F1 when classes are imbalanced; a non-LLM baseline as the bar |
| Base model | `MODELS` in `llmops/pipeline/train.py` (Hugging Face id + pinned revision) | measure f16 **and** Q4 for every model: 4-bit cost Qwen3-1.7B 7.5 points and Qwen2.5 nothing |
| Hosted models | `run_hosted.sh`, `prices.json`, the gateway's `litellm-config.yaml`, the model ARNs in the spec note | task-role access on exact ARNs, no API keys |
| Model size / CPU | `cpu`/`memory` of the `model` service in `deployments/<app>/deploy.yaml` | size from a measured load test, not a guess |
| Another app name | `infra-pilot deploy <new-app> --repo <copy of the stack>` | service names `model` / `gateway` (the `llm-*` runbooks only act on those names) |
| Free-text tasks | add a scorer in `common.py` (exact match or a rubric) | the same prompt, items and decoding for every model |

The serving stack, modules, alarms, dashboard and runbooks need no change for a new classifier: only the
GGUF in the model image and the gateway's route names.

**Reuse already exercised in this repository (evidence):**

| Swap | What changed | Result files |
|---|---|---|
| Base model, 3 models from 2 families | one `MODELS` entry each; Qwen3 needed one family-specific rule (thinking off) | `llmops/results/{train,convert}-{qwen2.5-0.5b,qwen2.5-1.5b,qwen3-1.7b}.json` and their score files |
| Training platform (Apple MLX → AWS SageMaker, PyTorch + PEFT, L4 GPU) | `llmops/pipeline/sagemaker/train_peft.py`, `launch_sagemaker.py`, `llmops/infra/sagemaker.tf`; same data, hyperparameters and scorer | `sagemaker-qwen2.5-1.5b.json` (0.861 vs 0.858 on the Mac) |
| Hosted provider (Bedrock → Google Gemini API, 10 Dec) | one backend class in `score.py`, one price entry, `run_gemini.sh` | `gemini-3.8-flash-{test,fiqa}-0shot.json` |
| Consumer of the deployed stack (Week 3 triage) | 4 `llm-*` runbooks and evidence collectors; the stack itself unchanged | `EVALS.md` §4.7, `llmops/results/drill-20261208-rollback.md` |

Not yet exercised: a second dataset or vertical (healthcare); the steps are in the table above.

## 7. Security
The controls below are implemented in the stack, the spec and the modules; the plan review shows how
each was checked.

| Control | How |
|---|---|
| IP-restricted entry | The ALB security group accepts only the operator's CIDR (given at deploy time, never committed). Staging puts CloudFront with HTTPS in front and accepts only CloudFront's prefix list. |
| Gateway key | `LITELLM_MASTER_KEY` (48 characters) is generated by Terraform into Secrets Manager (KMS-encrypted) and injected as a secret; every request needs it. |
| Rate and spend limits | Gateway rate limits per key; Bedrock is further capped by its own quotas and the account budget alerts ($30). |
| Model isolation | The model service has no load balancer and no public IP; it accepts traffic only from inside the VPC and is reached by the gateway through Cloud Map. The model image runs offline (weights baked in, sha256 checked). |
| IAM scope | The gateway task role may call only `bedrock:InvokeModel` and `bedrock:InvokeModelWithResponseStream` on three foundation-model ARNs; the model task role has no permissions; the `ecs-service` module rejects `*` actions (module test). |
| Delivery gates | TFLint, Checkov (+ custom checks), Trivy, gitleaks, Conftest; exceptions only through the environment-scoped risk register; human approval bound to the plan fingerprint. |
| Data | Public, MIT-licensed data only; no personal data in training or prompts; results store labels, timings and token counts only. |
| Operations | Triage tools are read-only; any change is an approved runbook (`infra-triage` skill). |

## 8. Limits
- One narrow task (3-class sentiment); a small tuned model winning here does not make it better in general.
- CPU serving has a throughput ceiling; above the break-even traffic level a GPU or a hosted model is cheaper.
- Claude on Bedrock needs the account's one-time Anthropic use-case form; until then Nova Pro is the quality reference.
- The benchmark ran from a laptop over the internet; in-AWS latency comes from the load balancer's metrics (per-minute resolution).
- Bedrock quotas cap hosted throughput too (Nova Pro: 25 requests/minute on this account).
- Dev uses HTTP on the ALB (restricted by source CIDR); HTTPS is the staging profile.
