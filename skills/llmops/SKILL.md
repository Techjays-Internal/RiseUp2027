---
name: llmops
description: Run the Week 2 LLMOps pipeline (prepare public data, baselines, LoRA fine-tune an open model, quantise to GGUF, score against hosted Bedrock models, report quality/latency/cost), publish the winning model into the serving stack, and deploy it behind the LiteLLM gateway with infra-pilot. Use when asked to "fine-tune a model", "compare the tuned model with hosted models", "rerun the LLMOps pipeline", "publish a new model version", "deploy the LLM gateway", "benchmark the model", "what does the model cost per request", or to reuse the blueprint for another dataset or model.
version: 1.0.0
---

# llmops: train, compare, publish and serve an open model, the human owns spend and apply

Code: `llmops/` (pipeline in `llmops/pipeline/`, results in `llmops/results/`). Serving stack:
`stacks/llm-gateway-demo/` (LiteLLM gateway + llama.cpp model server). Pattern and decisions:
`docs/LLMOPS-BLUEPRINT.md`. Release gate, model registry, canary and rollback:
`docs/LLMOPS-OPERATIONS.md`. Measured results: `EVALS.md` §4.8.

## When to use
- Retrain or re-score the finance sentiment model, or add a model to the comparison.
- Publish a new model version into the stack and deploy it (dev, then staging).
- Load-test the deployed gateway and refresh the cost/latency numbers and dashboard.
- Reuse the pipeline for another public dataset or another small open model.

Do not use it for generic app deployments (use `infra-deploy`) or for incidents on a running stack
(use `infra-triage`).

## Pipeline (make targets from the repository root)
| Step | Command | Runs on | Cost | Output |
|---|---|---|---|---|
| Set up | `make llmops-setup` | Mac | free | Python environment with the pinned dependencies |
| Data + baselines + train + quantise + score (local) | `make llmops` | Mac | free | `llmops/data/*.jsonl`, `manifest.json`, `results/{baseline,train,convert,*-ft-*}.json` |
| Training only | `make llmops-train` | Mac (MLX), or SageMaker spot with `python launch_sagemaker.py` | Mac free; SageMaker ~$0.10 | adapters, `work/gguf/*-{f16,q4_k_m}.gguf` |
| Hosted models | `make llmops-hosted` | Amazon Bedrock | < $2 per full run | `results/{nova-micro,nova-pro,qwen3-32b}-*.json` |
| Gemini (optional) | `GEMINI_SECRET_PROJECT=<project> make llmops-hosted-gemini` | Gemini API (key read from GCP Secret Manager, never printed) | < $0.50 | `results/gemini-3.8-flash-*.json` |
| Comparison | `make llmops-report` | Mac | free | `results/comparison.md` (macro F1, accuracy with 95% CI, McNemar) |
| Cost and break-even | `make llmops-cost` | Mac | free | `results/cost.md`, `cost-breakeven.png`, `cost-quality.png` |

The steps behind the targets are listed in `llmops/README.md` (one script per step; `llmops/pipeline/`).
If a target is missing in the Makefile, run the script from that table instead.

## Data checks (must pass before training)
`prepare.py` writes `llmops/data/manifest.json`. Read it and confirm:
- every source is public with a permissive license (here MIT) and a pinned revision;
- the label-mapping cross-check agrees (here 99.95% on 11,931 shared texts);
- duplicates, conflicting labels and **test texts that also appear in training** were removed (here
  54 leaked test texts removed: without that the test score is inflated);
- class counts: when one class dominates (here 65% neutral), report **macro F1**, not accuracy
  ("always neutral" scores 0.654 accuracy but 0.264 macro F1).
Stop and tell the engineer if any check fails or if a dataset might contain personal data.

## Release gate, registry and canary
Follow `docs/LLMOPS-OPERATIONS.md`. In short: a model version is promoted only if it beats the
current deployed version and the non-LLM baseline on macro F1 on the same pinned test set, with its
GGUF sha256, data revision and versions recorded; `llmops/pipeline/publish_model.sh <model tag>` copies
the GGUF, its sha256 and a model card into the stack's model image; rollback is the previous task
definition (runbook `ecs-rollback-task-definition`).

## Deploy the stack (the engineer approves)
1. Prepare to approval (Claude may run this; nothing changes in the cloud):
   `infra-pilot plan llm-gateway-demo --repo stacks/llm-gateway-demo [--env staging]`
2. Explain the review with the `infra-review` skill. Check by hand: the ALB is restricted to the
   operator CIDR, the gateway task role allows only `bedrock:InvokeModel*` on the three model ARNs,
   the model service is private, the model task is 2048 CPU / 4096 MB.
3. Hand over: the engineer runs `infra-pilot deploy llm-gateway-demo --repo stacks/llm-gateway-demo`
   (or `infra-pilot apply llm-gateway-demo`), types `yes`, and infra-pilot checks health (4/4 on 8 Dec).
4. Load test (from `llmops/pipeline/`): `python bench.py --base-url <gateway>/v1 --api-key-env
   LITELLM_MASTER_KEY --routes finance-local,nova-micro,qwen3-32b --label <label> --put-metrics` (use `--emf`
   when it runs in an ECS task), then `python alb_latency.py --bench <label>` and
   `python cost.py --bench <label>` (or `make llmops-cost`). Never paste the gateway URL or key into results.
5. Watch: `infra-pilot watch llm-gateway-demo` (alarms → triage → approved runbook).
6. Destroy the same day in dev: the engineer runs `infra-pilot destroy llm-gateway-demo`.

## Read the results
- `llmops/results/comparison.md`: the quality table. Compare on macro F1 and check the McNemar p-value
  before calling a win. 8 Dec: tuned Qwen2.5-1.5B Q4 0.858 vs Nova Micro 0.800 (5-shot 0.807),
  TF-IDF 0.772, Qwen3-32B 0.754, Nova Pro 0.740, Gemini 3.8 Flash 0.726, Mistral Large 3 0.725,
  DeepSeek V3.2 0.594, untuned 0.225.
- FiQA (a different source) shows generalisation: DeepSeek V3.2 0.654, Gemini 3.8 Flash 0.641 and Nova Pro 0.608 beat the tuned model 0.489.
  A tuned small model is a specialist; say so.
- Quantisation must be measured per model: Qwen2.5 lost nothing at 4-bit; Qwen3-1.7B fell 0.848 → 0.773.
- `llmops/results/live-benchmark-hardened.md` and `cost.md`: the model serves 2.81 req/s per 2-vCPU task at
  97% CPU, 0.62 s p50 in AWS (hardened stack); the stack costs $0.189/h, $0.019 per 1,000 requests at full load vs Nova Micro
  $0.002, Qwen3-32B $0.012, Nova Pro $0.050. Self-hosting wins on task quality and data control, not on
  price against Nova Micro.
- Dashboard: CloudWatch dashboard `llm-gateway-demo` (panels exported in `llmops/results/dashboard-hardened/`).

## Guardrails
- Public, licensed data only. Never upload or train on data with personal or customer information;
  never put real data in prompts sent to hosted models.
- Every step that spends money (Bedrock runs, SageMaker jobs, deploying the stack) needs the
  engineer's explicit approval first; state the expected cost. The shared $30 budget has alerts
  (`llmops/infra`); never raise it.
- Never run `terraform apply`/`destroy` or answer an approval prompt; the engineer types `yes`.
- Destroy the dev stack the same day it is deployed; say so in the hand-over.
- Never print or commit the gateway master key, account IDs, endpoints or IPs; results files keep
  model names, timings and token counts only.
- Do not claim a model is better from one number: quote the metric, the test set and the p-value.

## Changelog
- 2026-12-08 v1.0.0: created (Week 2 pipeline, make targets, data checks, deploy and results).
