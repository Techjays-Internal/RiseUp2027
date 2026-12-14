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
See `llmops/README.md` (hyperparameters and why: its "Hyperparameters" table): prepare (license, label-mapping and leakage checks) → non-LLM baselines → LoRA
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

### Scaling and alarms (Week 2 review feedback, 12 Dec)
Defined in `deployments/llm-gateway-demo/terraform/main.tf`; the numbers come from `llmops/results/bench-aws-hardened.json` (8 Dec).

| Setting | Value | From the measurements |
|---|---|---|
| Model autoscaling | 1-3 tasks, target **100 requests/min per model task** (gateway ALB `RequestCount` / model `RunningTaskCount`, module input `autoscaling_upstream_requests`) | One 2-vCPU task saturates at **2.81 req/s** (169/min, p95 10.8 s); at 1.72 req/s (103/min) server p95 is 3.04 s, the p95 alarm's threshold. 100/min = 1.67 req/s = 59 % of 2.81 |
| No CPU policy on the model | `autoscaling_cpu_target = null` | llama.cpp uses every thread for one request: CPU max 95.8 % at 1 in parallel, so CPU cannot tell 1 request from 16 |
| Model maximum | 3 tasks | 3 x 100/min = 300/min = the gateway's `finance-local` rpm limit; 3 x $0.079/h |
| Gateway autoscaling | 1-2 tasks, CPU 60 % | The gateway is not the bottleneck: it passed 7.55 req/s (Qwen3-32B route, 16 in parallel), 2.7x the model task's ceiling |
| p95 latency alarm | `llm-gateway-demo-gateway-response-time-p95`, ALB p95 > 3 s, 3 of 5 minutes | One model task reaches it at 1.72 req/s |
| Spend alarm | `llm-gateway-demo-gateway-bedrock-spend`, estimated Bedrock USD/h > **0.19**, 3 of 5 five-minute periods | 0.19 = measured hourly cost of the whole self-hosted stack (`cost.md`, 0.1893); the dashboard's token x price formula. At the gateway's rpm limits and measured tokens per request the ceiling is about 0.36 USD/h |
| Dashboard | First widget "Key alarms: p95 latency and spend" (`key_alarm_arns`), then all other alarms | `infra-pilot watch llm-gateway-demo` lists both (name prefix `llm-gateway-demo-` and tag `app`) |
| Account budgets | `infra-pilot-monthly` (USD 20, created by infra-pilot) and `infra-pilot-week2` (`llmops/infra/budget.tf`: 50/80/100 % actual, 100 % forecast, SNS) | Account-wide backstop; the CloudWatch spend alarm is the stack-level, near-real-time guard |

These inputs are also listed in `deployments/llm-gateway-demo/requirements.yaml`: `infra-pilot generate`, `deploy --regenerate` and AI remediation reject a main.tf that drops or changes one (`internal/generate/requirements.go`), and `go test` checks that the committed main.tf meets it. Unlike an edit to `deploy.yaml`, the file does not make a deploy regenerate Terraform.

Equal-concurrency comparison of every gateway model: `make llmops-bench-matrix LLMOPS_GATEWAY_URL=http://<alb>/v1`
(routes read from the gateway config: finance-local, nova-micro, nova-pro, qwen3-32b; 1, 4 and 8 in parallel;
the 50 golden-set prompts; no client retries, so 429s show as errors) → `llmops/results/bench-matrix-aws-matrix.md`.
Measured on 14 Dec 2026 in the owner's final run (360 requests per route: 3 levels x 120, no retries):

| Route | p50 (ms) at 1 / 4 / 8 | Errors at 1 / 4 / 8 | Correct | $ per 1,000 requests at 8 |
|---|---|---|---|---|
| finance-local (fine-tuned, self-hosted) | 1078 / 948 / 1023 | 0 / 2 timeouts* / 0 | **90%** | $0.0031 model, $0.0073 full stack† |
| qwen3-32b (Bedrock) | 776 / 778 / 796 | 0 / 0 / 0 | 85% | $0.0119 |
| nova-pro (Bedrock) | 936 / 1039 / 1211 | **20% / 56% / 67% HTTP 429** | 87–89% | $0.0469 |
| nova-micro (Bedrock) | 796 / 797 / 864 | 0 / 0 / 0 | 79% | $0.0021 |

\* The operator's laptop slept for about 12 minutes during finance-local at 4 in parallel; the two in-flight
requests timed out and that row's throughput is not comparable (the start/end clock shows 855 s against 150 s of
active time). `bench_matrix.py` now reports `host_suspended_seconds` per level so such a row is flagged, not hidden.

† **May include autoscaled tasks; not a per-task figure.** finance-local at 8 in parallel ran at 7.15 req/s,
2.5x the 2.81 req/s that one model task sustained on 8 Dec, which the autoscaling target rests on. The model
service autoscales between 1 and 3 tasks (`autoscaling_min_count = 1`, `autoscaling_max_count = 3`, target
100 requests/min per task counted on the gateway's load balancer, so the hosted routes benchmarked in the same
run count too; `deployments/llm-gateway-demo/terraform/main.tf`). The benchmark did not record how many model
tasks were running, and it asks for `max_tokens 5` (one-word labels), so each request is short. The 7.15 req/s
and the $ per 1,000 derived from it may therefore come from 2 or 3 tasks; use 2.81 req/s per task
(`bench-aws-hardened.json`) for capacity and break-even, as the table below does.
Findings: the fine-tuned model is the most accurate route and has no errors at 8 in parallel; Nova Pro is throttled
by the account's Bedrock quota at every level, so it cannot be the fallback at this load; Nova Micro is the cheapest
but the least accurate. Full table: `llmops/results/bench-matrix-aws-matrix.md`.

### Cold start
| Where | Step | Result |
|---|---|---|
| Laptop, Docker (Week 1, 0.5B model) | `up` to model healthy / gateway live / first completion | ~6 s / ~9 s / ~11.5 s (`stacks/llm-gateway-demo/README.md`) |
| AWS Fargate, model 0 → 1 task | update-service → task created → image pulled → started → first finance-local completion | **about 105 s to first token** (n = 2 valid runs: 104.0 s and 105.9 s; task created 9.5 / 9.7 s, image pulled 60.3 / 56.9 s, container started 97.6 / 91.8 s). Run 2 is invalid: its first token came at 11.3 s, before its container started (87.2 s), so the new task did not serve it. It is excluded here; the raw file `cold-start-model-aws.json` (14 Dec) is unchanged and its own `summary` still counts 3 runs |
| AWS Fargate, gateway N → N+1 | update-service → … → new target healthy in the ALB | **about 92 s to a healthy ALB target** (89.0, 96.9, 91.6 s; task created 3.9 s, image pulled 39 s, container started 76 s, medians of 3; `cold-start-gateway-aws.json`, 14 Dec) |

The script (`llmops/pipeline/cold_start.py`) suspends autoscaling during the measurement and restores the task
count and scaling afterwards. The model cold start sets how much headroom the scaling target needs (41 % today)
and whether scaling the model to zero when idle is acceptable.

### What would flip the recommendation
Today: the fine-tuned model for quality on this task (0.858 vs 0.800 for Nova Micro, the best hosted model on
the main test set), Nova Micro for the lowest price. Everything below is from `cost.md`, `comparison.md` and the
live benchmarks; derived values are arithmetic on those numbers.

| Factor | Today | Flips when |
|---|---|---|
| Load (break-even) | Self-hosted, model only, at full load: $0.0078 per 1,000 | Versus Qwen3-32B: self-hosted is cheaper only above **1.86 req/s** sustained per task (Nova Pro 0.44). Versus Nova Micro never on CPU (it would need 10.2 req/s per task; the measured ceiling is 2.81); a GPU (g6.xlarge) would need 104 req/s. At 10 % load the full stack costs $0.187 per 1,000 (modelled), more than every hosted model except Gemini 3.8 Flash |
| Quality delta | +0.058 macro F1 over Nova Micro for $0.0057 more per 1,000 requests (at full load) | A hosted model within the release gate's tolerance (0.01 macro F1, McNemar p ≥ 0.05) of 0.858 removes the reason to self-host. On text unlike the training data it has already flipped: on FiQA the tuned model scores 0.489 vs DeepSeek V3.2 0.654 and Nova Pro 0.608 |
| Dataset size | 3,000 training examples (from 9,408 after deduplication); 0.5B and 1.5B both reach 0.85 (f16) | **Estimate, not measured: below roughly 1,000 labelled examples (range about 800-1,300) Nova Micro would likely match the tuned model, and then wins on price.** Basis (500-item test split, macro F1): with 0 examples the base model scores 0.22-0.29 (`qwen2.5-*-base-q4-test-0shot.json`); with 3,000 the tuned 1.5B scores 0.858 against Nova Micro's 0.800 (0.807 with 5 shots), a 0.058 margin. No intermediate training size was run, so the curve between them is assumed, not observed: a log-linear gain of 0.03-0.05 macro F1 per doubling of data, a common shape for LoRA classifiers in this range, loses the 0.058 margin after 1.2-1.9 halvings (3,000 / 2^1.2 to 3,000 / 2^1.9). Sanity check: TF-IDF + logistic regression on the same 3,000 examples reaches only 0.772 (`baseline-tfidf-logreg.json`), so the margin comes from the pretrained model plus the labels, not the labels alone. To replace this estimate, train at 300 / 1,000 / 3,000 and score on the 500-item split (the 50-item golden set moves 0.02-0.03 per error) |
| Latency SLO | p95 alarm 3 s | One model task reaches server p95 3 s at about 1.7 req/s (3.04 s at 1.72). An SLO under 1 s favours hosted: Nova Micro server p95 0.33-0.39 s at 1-4 in parallel; self-hosted at 1 in parallel runs 0.85 req/s at $0.026 per 1,000 (model only), more than Qwen3-32B's $0.0118 |
| Cold start | Model about 105 s to first token on Fargate (14 Dec), so it cannot scale to zero under a seconds-level SLO | If model cold start is longer than the SLO tolerates, the model cannot scale to zero, so bursty or low traffic goes to hosted models (no idle cost) |
| Data residency | Hosted calls stay in the AWS account's region through Bedrock; Gemini is called outside AWS | A rule that no prompt may leave the account's own compute (or a region without these Bedrock models) makes self-hosting the only option, whatever the cost |
| Price changes | Nova Micro $0.0021, Qwen3-32B $0.0118 per 1,000 | Nova Micro would have to cost 3.6x more ($0.00215 → $0.00781), or Fargate about 72 % less, before self-hosting matches it; a 34 % Qwen3-32B price cut erases self-hosting's price advantage over it. Gemini 3.8 Flash list price doubles on 1 Jan 2027 |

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
