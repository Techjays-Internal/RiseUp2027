# infra-pilot eval baseline (historical measurements)

**Status: historical.** The figures below were measured by hand during real deployments and
experiments on 2026-12-02 to 2026-12-04, before the repeatable eval suite (`infra-pilot eval`)
existed. They are copied from the project knowledge base (`Vault/knowledge/metrics-and-improvements.md`,
`Vault/lessons/recurring-mistakes.md`) and from `llmops/results/` (the 3 Dec `llmops/finetune` run is superseded; see `llmops/README.md` History). They are not produced by
`infra-pilot eval` and cannot be re-run with it (they involved real-cloud applies). New, comparable
data points are the files in `evals/results/`; compare runs with `infra-pilot eval --compare <previous.json>`.

Only public test repositories are listed. Every real-cloud test deployment was destroyed afterwards.

## 1. Self-healing: rounds to a working deployment (real AWS, us-east-1)

| App | Before self-healing (2026-12-03, early) | With self-healing / fixes in code |
|---|---|---|
| static-site (MDN HTML; CloudFront → ALB → ECS nginx) | — | **1 automatic round** (generated Dockerfile: nginx on port 80 as non-root) |
| example-voting-app (vote, result, worker, Redis, Postgres; 74 resources) | 1 automatic Terraform remediation + 1 app change (password from env) | **0 rounds** on the 2026-12-04 final test (apply 73/73, verify 7/7) |
| aws-python-http-api-with-dynamodb (5 Lambda functions, DynamoDB) | 2 rounds (module/prompt fix; reserved-concurrency fix) | create/list/get/update/delete all 200 after the fixes moved into modules and prompts |
| voting-eks (voting app on EKS) | 6 attempts (NAT routes in stage 1, EBS Pod Identity, stale add-on, stale lock) | all four causes fixed in code (lessons P35, P36; two-stage deploy P20) |

## 2. Speed

| Step | Before | After | Change |
|---|---|---|---|
| `terraform init` per run | 3m02s (Terraform module-manifest hang, P19) | **2 s** | ~90× faster |
| Fresh run to approval (scan, AI spec, AI Terraform, build, plan, checks, AI review) | — | about 6 min | |
| Re-plan with reuse | — | about 1.5 min | |
| Security checks (6 scanners in parallel) | — | 3–7 s | |
| AI risk review | — | 14–29 s | |

## 3. Guards that turned silent failures into caught errors

| Failure seen (lesson) | Before | After (guard, with tests) |
|---|---|---|
| AI misnamed an nginx config file and hid it behind `fileexists()` (P24) | nginx served its default page; deployment "healthy" but wrong | `GuardFiles` rejects `fileexists()` and any file not read from `files/<service>/<basename>`; the AI must repair before validate passes |
| Two public services given the same privileged local port (P37) | port-forward check failed on EKS | guard rejects local ports < 1024 and duplicates |
| Typo in infra-pilot's own provider file (P18) | 8 min of pointless AI repairs | errors in infra-pilot-written files fail fast (no repair rounds spent) |
| Plan-time policies blind on first deploys (P15) | IP-001/IP-002 never ran | configuration-level checks added; found by a planted-issue retest |
| AI chose a cloud that was not configured (P30) | invalid target | target choice offers and accepts only configured clouds |

`infra-pilot eval` now measures these continuously: guard violations and repair rounds per case
(`terraform.guard_violations`, `terraform.repair_rounds`) and whether the target meets each case's
hard constraints (for example "needs a TCP datastore → not Cloud Run").

## 4. Week 2 fine-tuning (500 held-out examples; superseded 3 Dec run, current results in `llmops/results/` and EVALS.md §4.8)

| Metric | Base Qwen2.5-0.5B-Instruct (4-bit) | LoRA fine-tuned |
|---|---|---|
| Accuracy | 0.322 | **0.836** |
| Macro F1 | 0.331 | **0.798** |
| Latency p50 / p95 (Mac GPU) | 22 / 25 ms | 30 / 34 ms |

## 5. Repository

| Metric | Before | After |
|---|---|---|
| Repository size | 16 GB (per-directory Terraform providers) | 2.8 MB source |
| Go code (2026-12-04 refactor) | 31 packages, 98 files + 59 test files | 24 packages, 65 files + 44 test files; coverage 64.3% → 64.4% |
