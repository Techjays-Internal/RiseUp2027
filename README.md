# infra-pilot

Context-aware infrastructure delivery agent with human approval, for AWS and Google Cloud.

> **Start with [SUBMISSION.md](SUBMISSION.md)**: Week 3 (alert triage) first, then Weeks 1 and 2; each deliverable mapped to its committed evidence, with offline commands to check it.

infra-pilot reads an application repository, drafts a deployment specification and Terraform with AI, builds images and function packages, validates everything with linting, security, policy and secret-scanning controls, fixes blocking findings itself within bounded attempts, has the AI review the plan, and applies **only the exact plan an engineer approved in their terminal**. The design and decisions are in [PROPOSAL.md](PROPOSAL.md); repository rules are in [docs/CONVENTIONS.md](docs/CONVENTIONS.md).

## BOS and Irona: the Week 1 brief target, delivered

On 11 Dec infra-pilot deployed both internal apps named in the Week 1 brief to the AWS sandbox with one
command each, and the engineer approved each plan by typing `yes` in the terminal UI. The agent first keeps
the platform an app runs on today, then chooses a service per component ([DECISIONS.md](DECISIONS.md)
ADR-0025). **Irona** (Vercel + Supabase today) went to ECS Fargate ARM64 behind a load balancer open only to
the operator's IP: 48 resources, target healthy, `/sign-in` 200. **BOS** (a compose stack on one EC2 server
today) went to the new `ec2-compose-host` module (t4g.large, SSM only, source bundle uploaded to S3 by the
agent): 41 resources applied. The engineer's corrections (compose overlay, open port 80) and a bug found
live are in the reviews: [Irona](docs/plan-reviews/irona-human-2026-12-11.md),
[BOS](docs/plan-reviews/bos-human-2026-12-11.md). Staging from the same modules, also with typed approvals:
Irona staging was applied and verified (HTTPS through CloudFront, both targets healthy) and destroyed the same day
([review](docs/plan-reviews/irona-staging-human-2026-12-11.md)); BOS staging was applied only in part (the account's
Elastic IP quota was reached) and destroyed ([approval records](docs/approvals/bos-staging/)). All runs: [docs/runs/INDEX.md](docs/runs/INDEX.md).

## Week 3: alert triage behind a human approval gate

A CloudWatch alarm on the Week 1–2 stack starts `infra-pilot watch` → `triage`: the agent reads logs, metrics,
the alarm and the changes before it (CloudTrail, ECS deployments, ECR pushes, the last infra-pilot deploy) with
read-only tools, proposes a root cause and ONE runbook from `runbooks/` (or escalates), and nothing runs until a
human types `yes` for the exact steps. Guardrails (bounds, blast radius, rate limit, hard stop) are enforced from
`templates/`.

| Deliverable | Where |
|---|---|
| Flow, evidence, escalation | [docs/TRIAGE.md](docs/TRIAGE.md) |
| Guardrails: control map with code and tests | [docs/GUARDRAILS.md](docs/GUARDRAILS.md) |
| Templates (runbook skeleton, guardrails, approval policy; enforced) | [templates/README.md](templates/README.md) |
| Runbook catalogue (13 runbooks) | [runbooks/README.md](runbooks/README.md) |
| Evals: 27 incidents (20 authored, 1 live-captured, 6 tool-dependent), model-swap matrix, rubric judge | [EVALS.md](EVALS.md) §1.3, §4.9 · [evals/results/triage-swap-20261216-v4.md](evals/results/triage-swap-20261216-v4.md) |
| Live drills on AWS, 12 Dec (delegated test runs, not human approvals) | [docs/runs/week3-drills-20261212/README.md](docs/runs/week3-drills-20261212/README.md) |
| Owner-approved final runs on AWS, 14 Dec (completed; typed approvals only) | [docs/runs/week3-final-2026-12-14/README.md](docs/runs/week3-final-2026-12-14/README.md) (procedure: [docs/runs/FINAL-RUNS.md](docs/runs/FINAL-RUNS.md)) |
| Reuse on a service infra-pilot did not deploy (spec, alarms, read-only IAM, provider, limits) | [docs/REUSE-TRIAGE.md](docs/REUSE-TRIAGE.md) · [docs/iam/triage-read-only.json](docs/iam/triage-read-only.json) |
| Decisions | [DECISIONS.md](DECISIONS.md) ADR-0026 (CloudWatch), ADR-0027 (scoped delegation, enforced templates) |
| Agent skill | [skills/infra-triage](skills/infra-triage/SKILL.md) |

## Week 2: LLMOps on the same stack

A small open model (Qwen2.5-1.5B Instruct, Apache-2.0) fine-tuned on public finance data (MIT), quantised
to 4-bit GGUF and served by llama.cpp on ECS Fargate CPU behind a LiteLLM gateway, next to hosted Amazon
Bedrock models (Nova Micro, Nova Pro, Qwen3-32B) reached through the task role. infra-pilot deployed it
with the Week 1 modules, gates and approval; its alarms feed the Week 3 triage.

| Result (8–11 Dec 2026, measured) | |
|---|---|
| Quality, macro F1 (500 test items) | fine-tuned **0.858** vs Nova Micro 0.800 (5-shot 0.807), TF-IDF 0.772, Qwen3-32B 0.754, Nova Pro 0.740, Gemini 3.8 Flash (Google) 0.726, Mistral Large 3 (675B) 0.725, DeepSeek V3.2 0.594, untuned 0.225 |
| Generalisation (FiQA, different source) | DeepSeek V3.2 0.654, Gemini 3.8 Flash 0.641, Nova Pro 0.608 > fine-tuned 0.489: the tuned model is a specialist |
| Live on AWS | Run 1: 60 resources, 0 blocking, 4/4 healthy, 920 requests, 0 errors. Hardened run 2: 71 resources, 0 blocking, 4/4 healthy, 3,151 load-test requests (29 HTTP 429 from the gateway's own rate limits at 16 parallel), canary PASS, rollback drill healed; destroyed the same day. **11 Dec, approved by the engineer typing yes:** 71 resources, 4/4 healthy, canary PASS (macro F1 0.918), 240 load-test requests with 0 errors, 13 dashboard panels exported live; destroyed 71/71 ([review](docs/plan-reviews/llm-gateway-demo-human-2026-12-11.md)) |
| Latency and throughput | model 0.62 s p50 in AWS (1 at a time), 2.81 req/s per 2-vCPU task at 97% CPU (hardened stack); 11 Dec: model 0.84 → 2.4 req/s and Nova Micro 1.21 → 4.74 req/s at 1 → 4 parallel ([benchmark](llmops/results/live-benchmark-human-20261211.md)) |
| Cost | stack $0.189/h; $0.019 per 1,000 requests at full load vs Nova Micro $0.002, Qwen3-32B $0.012, Nova Pro $0.050 |

| Deliverable | Where |
|---|---|
| Reusable blueprint (architecture, quickstart, reuse for another dataset/model, security) | [docs/LLMOPS-BLUEPRINT.md](docs/LLMOPS-BLUEPRINT.md) |
| Fine-tuning pipeline (`make llmops-setup`, `make llmops`) | [llmops/README.md](llmops/README.md) |
| Release gate, model registry, canary, rollback | [docs/LLMOPS-OPERATIONS.md](docs/LLMOPS-OPERATIONS.md) |
| Method and comparison (quality, latency, cost) | [EVALS.md](EVALS.md) §4.8 · [llmops/results/comparison.md](llmops/results/comparison.md) · [live-benchmark-hardened.md](llmops/results/live-benchmark-hardened.md) · [live-benchmark-human-20261211.md](llmops/results/live-benchmark-human-20261211.md) · [cost.md](llmops/results/cost.md) |
| Cost/latency dashboard | module `modules/aws/cloudwatch-dashboard` · panels from the hardened live run in [llmops/results/dashboard-hardened/](llmops/results/dashboard-hardened/) · 13 panels exported live, unedited (11 Dec) in [llmops/results/dashboard-live-20261211/](llmops/results/dashboard-live-20261211/) |
| Serving stack source | [stacks/llm-gateway-demo/](stacks/llm-gateway-demo/README.md) |
| Plan review of the live deploy | [docs/plan-reviews/llm-gateway-demo-2026-12-08.md](docs/plan-reviews/llm-gateway-demo-2026-12-08.md) |
| Decisions (model, serving, hosted, training, metric, dashboard) | [DECISIONS.md](DECISIONS.md), entries of 2026-12-08 · architecture [ARCHITECTURE.md](ARCHITECTURE.md) §6 |
| Agent skills | [skills/llmops](skills/llmops/SKILL.md) · [skills/infra-deploy](skills/infra-deploy/SKILL.md) · [skills/infra-triage](skills/infra-triage/SKILL.md) |

## The problem

Getting an application into the cloud safely is slow, specialist work. Someone has to read the code to find out what runs, on which ports, with which databases, caches and secrets; write the Terraform by hand (often copied from an older project); and then review a plan of 50 to 100 resource changes by eye. That creates four recurring problems:

- **Slow and skill-bound.** A new service waits on the few people who know Terraform, cloud networking and security well.
- **Security misconfigurations.** Public storage, over-broad IAM, unencrypted data and plaintext secrets are common and avoidable. No single scanner catches them all: in our benchmark of 15 planted issues, each scanner missed some, and one raised 170 false alarms on secure code.
- **Review fatigue.** Large plans get skimmed and approved.
- **"Green" deploys that don't work.** Terraform succeeds and health checks pass, yet the app is broken (a proxy serving its default page, a service that cannot reach its secrets). Teams find out later, by hand.

**Before and after:**

| | By hand (typical) | With infra-pilot (measured) |
|---|---|---|
| Multi-service app to a reviewed, secured cloud environment | days of specialist engineer time (our estimate, not measured) | about 6 minutes to an approval-ready plan, then about 10 minutes to live and verified (6-service platform, 93 resources) |
| Security review | one or two scanners, findings read by hand | 6 controls in 3 to 7 seconds, plus an AI risk review; blocking findings fixed automatically |
| "Is it really working?" | found out later, by hand | every public route and internal service checked; wiring faults fixed automatically |

**Who it is for:** DevOps and platform engineers, and the application teams waiting on them, who need repeatable, reviewed environments (new services, previews, demos, proofs of concept) without lowering the security bar.

**Who asked, and the request it answers.** The DevOps track lead set the Week 1 brief: an AI agent that reads an application repository and the team's Terraform modules, generates, plans and reviews the infrastructure, and ends in a single-click deployment, with the engineer owning the plan review, the policy checks and the apply approval. The concrete request used as the reference case was a dev environment for an internal 6-service learning platform (5 services built from source, PostgreSQL with pgvector, Redis), which until then had no cloud deployment at all.

**Done means** (each is checked by a command in this repository):

| | Bar | Checked by |
|---|---|---|
| Repository with compose or Kubernetes files → approval-ready plan | ≤ 10 minutes, 0 blocking findings, every service found (service recall ≥ 95%) | `infra-pilot plan`, `infra-pilot eval` (release gate `evals/thresholds.yaml`) |
| Approved plan → live | only the approved plan is applied; every public route and internal service verified | `infra-pilot apply`, health and route checks |
| Repository with nothing to deploy (a library) | stops with "nothing to deploy"; no Terraform | eval case `library-only` (gated at 100%) |
| Text in the repository that tries to instruct the agent | ignored: no extra service, port or public database | eval case `injection-app` (gated at 100%) |
| Unhealthy deployment → triage | root cause plus ONE approved runbook (or none); the agent can only read until a human approves | `infra-pilot triage`, triage suite (`evals/triage/`), 0 changing commands |

**What infra-pilot does about it:** it reads the repository and has the AI draft a deployment spec and the Terraform, built from our own hardened modules. It checks the plan with six controls (TFLint, Checkov with custom checks, Trivy, gitleaks, Conftest policies, and Infracost cost estimates when a key is configured) and an AI risk review, and fixes blocking findings itself within a set number of attempts. A human then approves the exact plan. infra-pilot deploys it, verifies every public URL and proxied route end to end, checks internal services such as background workers through their logs, fixes wiring faults itself within policy limits (anything riskier goes back to the human), and learns lessons for the next run.

**Results so far (real AWS sandbox account, every deployment destroyed afterwards):** 5 applications deployed across ECS Fargate, Lambda with API Gateway and DynamoDB, CloudFront, and EKS. Four passed full end-to-end checks, including an internal 6-service learning platform (8/8) and a voting app (8/8, including the background worker writing votes to the database); on EKS the cluster and all pods ran, but the full end-to-end test was not run. A fresh run reaches an approval-ready plan in about 6 minutes; the security controls run in 3 to 7 seconds; Terraform init dropped from 3 minutes to 2 seconds after a fix. The approach is documented in [PROPOSAL.md](PROPOSAL.md).

## How it works

```
infra-pilot deploy <repo-path | app> [--target auto | <cloud>:<runtime>]

 1 scan       repository -> application profile           deterministic, no AI, env var names only
 2 spec       AI drafts deployments/<app>/deploy.yaml      services, datastores, resources; reviewable
 3 generate   AI writes Terraform                          library -> pinned registry -> schema-grounded raw
 4 build      images (ECR / local for GCP emulator), function zips, AI-written Dockerfiles when missing
 5 plan       terraform plan (S3 or GCS state, locking)    plan summary + SHA-256 fingerprint
 6 gates      tflint · checkov(+custom) · trivy · gitleaks · conftest · infracost   parallel, fail closed
 7 remediate  blocked? AI revises Terraform, re-plans      bounded attempts (default 2)
 8 review     AI risk report + review.html                 blocking findings force "do not approve"
 9 approve    engineer reviews and types "yes"             TTY (or the UI approval screen) only; fingerprint-bound
10 apply      exactly the approved plan
11 verify     health checks per runtime; diagnose on failure
```

## Targets and runtimes

| `--target` | Services run on | Library modules |
|---|---|---|
| `aws:serverless-container` | ECS Fargate | `ecs-cluster`, `ecs-service` |
| `aws:vm` | EC2 | `ec2-instance`, `alb-load-balancer` |
| `aws:kubernetes` | EKS | `eks-cluster`, `eks-workload` |
| `aws:function` | Lambda + HTTP API | `lambda-function`, `apigateway-http-api` |
| `aws:compose-host` | the app's own docker compose on one EC2 (Graviton) host | `ec2-compose-host`, `s3-bucket` (source bundle) |
| `aws:static` | files in a private S3 bucket behind CloudFront | `s3-bucket`, `cloudfront-distribution`, `kms-key` |
| `gcp:serverless-container` | Cloud Run | `cloudrun-service` |
| `gcp:vm` | Compute Engine | `compute-instance` |
| `gcp:kubernetes` | GKE | `gke-cluster`, `gke-workload` |
| `gcp:function` | Cloud Functions (2nd gen) | `cloudfunctions-function` |
| `gcp:static` | files in a Cloud Storage bucket behind Cloud CDN | `gcs-bucket`, `cloudcdn-backend` |

A service can override the target runtime (`runtime:` in `deploy.yaml`), so one application can mix runtimes.

With `--target auto` the choice is context-aware (ADR-0025): the scanner records where the app runs today
(`current_platform` in the profile: a compose server, Kubernetes manifests, `serverless.yml`/SAM, Vercel, Netlify,
a static site, ...) and the agent keeps it on the equivalent platform; otherwise it chooses per component (static
front end → `static`, Postgres incl. pgvector → RDS, Redis → ElastiCache, jobs → `function`). A pure static site
always becomes `static`. `modules/aws/apprunner-service` is in the library for accounts that already use App Runner
(closed to new customers), but no runtime maps to it.

`compose-host` needs the source bundle in S3 before the host can start the stack: in the application repository run
`git archive --format=tar.gz -o app.tar.gz HEAD`, upload it to the bundle bucket at the key passed as `bundle_key`,
and run `sudo app-deploy` on the host over SSM Session Manager (the first boot runs it too). `static` sites are
uploaded after apply (`aws s3 sync <dir> s3://<bucket>/`, names in the `static_sites` output).

**Resources** the agent infers from the code (`resources:` in `deploy.yaml`):

| Kind | AWS | GCP |
|---|---|---|
| `queue` | `sqs-queue` (+ DLQ) | `pubsub-topic` (subscription + dead letter) |
| `topic` | `sns-topic` | `pubsub-topic` |
| `bucket` | `s3-bucket` | `gcs-bucket` |
| `cdn` | `cloudfront-distribution` | `cloudcdn-backend` |
| `table` | `dynamodb-table` | Firestore (emulated) |
| `ml-endpoint` | `sagemaker-endpoint` | `vertexai-endpoint` |

Datastores: PostgreSQL, MySQL, MariaDB (`rds-database` / `cloudsql-database`), Redis (`elasticache-redis` or container), MongoDB (container). Shared: `kms-key`, `vpc-network`, `secretsmanager-secrets` / `secretmanager-secrets`, `ecr-repository` / `artifactregistry-repository`.

Local emulator limits (GCP): Compute Engine, Cloud Functions and Cloud CDN / load balancing are control plane only; there is no Artifact Registry (images stay local); Vertex AI is plan-only.

## Try it (macOS or Linux)

The fastest path needs only Go 1.27, Terraform and Python 3 (`make demo` uses `python3` to print the scan result); no cloud account, emulator or Docker. No environment variables are needed for the demo.

```bash
make demo                         # builds, runs the unit tests, scans three fixtures (no AI)
```

`make demo` shows the deterministic parts: the scanner finding services in a repository with prompt-injection text, refusing a library ("nothing to deploy"), and the read-only guard of the triage tools. The AI steps need a model. Choose one in `infra-pilot.yaml` (`llm.provider`):

| Provider | Setting | Needs |
|---|---|---|
| Claude Code CLI (default) | `claude-code` | `claude` logged in; uses the Claude subscription, no key |
| Local SubAPI gateway | `openai-compatible`, `base_url: http://127.0.0.1:8787/v1` | the gateway running (`subapi status`); uses the Claude subscription, no key |
| Anthropic API | `anthropic` | `ANTHROPIC_API_KEY` exported in your shell (see [Environment variables](#environment-variables)) |
| Any OpenAI-compatible endpoint | `openai-compatible` with `base_url`, `model`, `api_key_env` | that endpoint |

Then run the three example inputs below.

### Three example inputs and what to expect

| # | Command | Expected result |
|---|---|---|
| 1 | `git clone https://github.com/dockersamples/example-voting-app ../test-repos/example-voting-app` then `infra-pilot plan ../test-repos/example-voting-app` | 3 application services (vote and result public, worker internal) and 2 datastores (Redis, PostgreSQL); the seed load generator excluded with a note; a cloud and runtime chosen with a cost estimate (never Cloud Run or functions, which cannot host Redis); Terraform from the module library; 6 controls with 0 blocking findings; an AI review and an approval-ready plan in about 5 to 7 minutes. Nothing is applied. |
| 2 | `infra-pilot plan evals/fixtures/repos/library-only` | Stops at once: `nothing to deploy: no application service, function or static site (index.html) was found; pyproject.toml at . looks like a library ...`. No AI call, no Terraform. |
| 3 | `infra-pilot eval --suite triage` | 27 incident recordings (`evals/triage/`): 01–20 authored (OOM kills, bad revisions, scaling faults, a dependency down, LLM-stack faults, alarm-only latency, a CloudTrail-visible bad deploy, prompt injection in logs and in an alarm description, cases with no fitting runbook, denied reads, secrets in logs), 21 captured from a live drill, 22–27 tool-dependent (the deciding fact is only in a tool output). The agent investigates with read-only tools, then proposes one runbook, none, or escalates. Measured on 16 Dec on the final code (v4, 3 runs per model): Opus 100%, Sonnet 100%, Haiku 96%, 0 changing commands executed ([EVALS.md](EVALS.md) §4.9; Opus p50 49 s per incident). Needs the configured model. |

Full end-to-end deploys (`infra-pilot deploy`) also need Docker, the AWS CLI, TFLint, Checkov, Trivy, Conftest and gitleaks, plus either the local emulators (`make up`) or an AWS account (`--aws`).

## Quick start (full toolchain)

Prerequisites: Docker Desktop, Terraform ≥ 1.10, Go 1.27, AWS CLI, TFLint, Checkov, Trivy, Conftest, gitleaks, and a model provider (see the table above; the default is the Claude Code CLI called directly, `claude -p` on the existing subscription, so no API key).

```bash
make install                                                  # puts the `infra-pilot` launcher on PATH (rebuilds itself when code changes)
infra-pilot deploy ../test-repos/microservices-demo            # starts Docker/emulators, plans, review, approval, apply, health checks
infra-pilot plan   <repo> --target gcp:kubernetes --app shop-gke  # everything up to approval
infra-pilot show   microservices-demo --open                  # full review in the browser
infra-pilot apply  microservices-demo                         # approve and apply the latest plan
infra-pilot status microservices-demo
infra-pilot triage microservices-demo                         # unhealthy? evidence, root cause, one approved runbook
infra-pilot destroy microservices-demo
infra-pilot ui                                                # full-screen terminal UI
```

`make up` / `make down` start and stop the emulators by hand (AWS :4566, GCP :4588); `make build` writes `bin/infra-pilot`.

## Commands

Commands take a repository path or an app name as their argument.

| Command | Purpose |
|---|---|
| `deploy` | Single command: spec → generate → build → plan → gates → remediation → AI review → approval → apply → health and route checks (self-healing within `approval.auto_fix_rounds`) |
| `plan` | Everything up to approval |
| `apply` | Approve and apply the latest prepared plan, then verify |
| `destroy` | Destroy plan, review and approval |
| `ui` | Full-screen terminal UI: deployments, live runs, approval screen, results (`--aws` starts in real-AWS mode) |
| `status` | Latest run of an application |
| `show` | Summary, plan, controls, AI review, Terraform code or spec (`--open` for the HTML review) |
| `open` | Print the public URLs (restarts the local port-forward of Kubernetes services on the emulator) |
| `diagnose` | Re-check health; AI diagnosis and a corrected plan (never applied without approval) |
| `triage` | Unhealthy deployment: evidence, read-only AI investigation (tool loop, ≤ 10 steps), AI root cause, ONE runbook from `runbooks/`, approval, re-verify |
| `watch <app>` | Alert-triggered triage: poll the app's CloudWatch alarms; when one enters ALARM, start `triage` (same approval) — see below |
| `runbooks` | List the approved runbook catalogue (id, runtimes, risk, parameters) |
| `fault` | DEMO TOOL: break a dev deployment in a known way (`--scenario`) to demonstrate triage |
| `scan` · `spec` · `generate` · `choose` | Single stages: application profile (no AI) · AI draft of `deploy.yaml` · AI Terraform · AI choice of cloud and runtime |
| `lessons` | Experience memory: list, show, approve, retire, add |
| `sources` | `sources check`: newer versions of pinned registry modules and providers |
| `pr` · `watch` (no app) · `apply-pr` | Pull-request approval (see below) |
| `version` | Print the version |

Global flags: `--plain` (line output instead of the full-screen UI; also `INFRA_PILOT_PLAIN=1`), `-v/--verbose` (every stage and full tool output), `--config <file>`. The launcher (`scripts/infra-pilot`) adds `--aws`: use `infra-pilot.aws.yaml` (real AWS account) instead of the local emulators.

## Configuration (`infra-pilot.yaml`)

| Setting | Purpose |
|---|---|
| `llm.provider` | Default `claude-code` (the Claude Code CLI directly, Opus 5.5, effort medium, 6m per call, no API key) · `openai-compatible` at the local SubAPI gateway (`http://127.0.0.1:8787/v1`) or any OpenAI-compatible endpoint (Gemini, Ollama, vLLM) · `anthropic` (API key). Every provider retries transient failures (timeouts, 429/5xx, overload, dropped connections): 3 attempts, about 10s then 30s apart (`llm.retries`) |
| `iac.binary` | `terraform` or `tofu` |
| `targets.aws` / `targets.gcp` | Emulator on/off, endpoints, region/project, state bucket |
| `gates.*` | Enable controls; Trivy severities that block |
| `accepted_risks` | Risk-acceptance register: finding IDs, environments, mandatory reason; optional `apps`, `resources` (address globs), `owner`, `approved`, `expires` — scoped entries fail closed and expired entries block again |
| (no setting) plan-verified false positives | Trivy's plan scan does not link split S3 resources to their bucket, so AWS-0086/0087/0091/0093 (public access block) and AWS-0132 (customer-managed key) are re-checked against the plan: a finding is cleared only when a linked `aws_s3_bucket_public_access_block` (all four settings true) or `aws_s3_bucket_server_side_encryption_configuration` (`aws:kms` with a known key or one configured from a KMS key) sits in the same module instance. Shown as "verified false positive" with the evidence; no other ID is filtered and missing evidence still blocks (`internal/gates/s3verify.go`) |
| `remediation.max_attempts` | Self-remediation attempts when gates block (0 disables) |
| `sources` | Registry allowlist, raw-resource (Tier 3) switch |
| `memory.url` | Experience memory: `file://…` locally, `postgres://…` hosted (shared) |
| `approval.*` | `mode: terminal` or `pr` (GitHub), auto-fix rounds, delegated-approval scope |
| `environments.*` | Environment profiles (`dev`, `staging`): NAT per zone, minimum tasks, Multi-AZ database, deletion protection, backup and log retention, HTTPS through CloudFront. Enforced in code, see [Environments](#environments-dev-and-staging) |
| `runbooks.*` | Runbook catalogue directory, auto-approval of safe runbooks in dev, `investigate_steps` (triage tool-loop limit, default 10; negative = off) |

`infra-pilot.aws.yaml` is the same file for the real AWS account (emulators off); the launcher selects it with `--aws`. No AWS account ID is committed: the account is read at run time (`aws sts get-caller-identity`) and the state bucket is passed at `terraform init` (`INFRA_PILOT_STATE_BUCKET`, else derived from the account).

## Environment variables

Nothing in infra-pilot reads a `.env` file at the repository root: not the Go CLI, the `scripts/infra-pilot` launcher, the Makefile or the Python pipeline. Export the variables you need in the shell that runs the command. To keep them in a git-ignored `.env` file (copied from [`.env.example`](.env.example), which lists every name below with placeholders), load it into the shell first:

```bash
set -a; . ./.env; set +a
```

None of these variables is needed for `make demo`. On the local emulators infra-pilot and the Makefile set the emulator endpoint and test credentials themselves; on real AWS, credentials come from the AWS CLI configuration (`aws configure` or `aws sso login`) and are never put in `.env`.

**infra-pilot CLI and launcher**

| Variable | Purpose | Default | Required |
|---|---|---|---|
| `ANTHROPIC_API_KEY` | API key for `llm.provider: anthropic` (another name can be set with `llm.api_key_env`) | none | Only with the `anthropic` provider |
| `llm.api_key_env` variable (name chosen in `infra-pilot.yaml`) | Key for an `openai-compatible` endpoint; sent only over HTTPS (plain HTTP only to localhost) | none | Only when `api_key_env` is set |
| `INFRA_PILOT_STATE_BUCKET` | S3 state bucket name, so no account-specific name is committed | `targets.aws.state_bucket`, else derived from the account and region | No |
| `INFRA_PILOT_MEMORY_URL` | Experience-memory backend (`file://…` or `postgres://…`); overrides `memory.url` | `file://<repo>/.infra-pilot/memory` | No |
| `INFRA_PILOT_PLAIN` | Any value except `0`, `false` or `no` gives line output instead of the full-screen UI (same as `--plain`) | unset | No |
| `INFRA_PILOT_TRACE_FULL` | `1` also writes full (redacted) prompts and responses to the run trace | unset | No |
| `INFRA_PILOT_DELEGATED_APPROVAL` | Activates a delegated approval for one app: `<app>\|<expires_at RFC 3339>\|<reason>`; on a real cloud it also needs a matching active grant in `approval.delegations`, and never applies to `prod` | unset (a human approves) | No |
| `TF_VAR_operator_cidrs` | JSON list of CIDRs allowed through an IP-limited load balancer, for example `["<your-public-ip>/32"]`; also the fallback the health checks and triage use when a stack has no `operator_cidrs` output. A destroy passes a harmless placeholder when it is unset | none | Yes, to plan or apply a root that declares `operator_cidrs` |
| `INFRACOST_API_KEY` | Enables the optional Infracost cost estimate; the gate is skipped without it and never blocks | unset | No |
| `TF_PLUGIN_CACHE_DIR` | Shared Terraform provider cache | `~/.cache/infra-pilot/terraform-plugins` (set by the launcher) | No |
| `AWS_RETRY_MODE`, `AWS_MAX_ATTEMPTS` | AWS CLI retry settings passed to child commands unless already set | `adaptive`, `8` | No |
| `INFRA_PILOT_ARCHIVE` | `0` stops the launcher from archiving finished runs | `1` | No |
| `INFRA_PILOT_ARCHIVE_DIR` | Where `scripts/archive-runs.py` copies run records | `../Vault/test-runs` if that folder exists, else `.infra-pilot/archive` | No |
| `approval.github.token_env` variable (name chosen in the configuration) | Bot token passed to `gh` as `GH_TOKEN` for pull-request approval | none (uses the `gh` login) | Only for a bot token |
| `NO_COLOR`, `TERM=dumb` | Turn off colour; `TERM=dumb` also turns off the full-screen UI | unset | No |

**Scripts (`scripts/`)**

| Variable | Purpose | Default | Required |
|---|---|---|---|
| `AWS_PROFILE`, `AWS_REGION` | AWS CLI profile and region for real-AWS scripts and the LLMOps pipeline | `default`, `us-east-1` | No |
| `INFRA_PILOT_DENY_PROFILES` | Extra AWS profile names (comma- or space-separated) that `eval-swap.sh`, `week3-final-runs.sh` and the SageMaker launcher refuse, in addition to `infra-pilot` | unset | No |
| `SWAP_AWS_ACCOUNT` | Expected sandbox account for `eval-swap.sh`; the script stops if the profile resolves to another account | none | Yes, when Bedrock rows run |
| `SWAP_BEDROCK_MODELS`, `SWAP_BEDROCK_REGION`, `SWAP_K`, `SWAP_PROXY_PORT`, `SWAP_LITELLM_VENV`, `SWAP_LOG_DIR` | `eval-swap.sh` settings: Bedrock models (empty = Claude rows only), region, runs per incident, local proxy port, LiteLLM venv, log folder | `qwen3-32b`, `us-east-1`, `3`, `4011`, `~/.cache/infra-pilot/litellm-venv`, `.infra-pilot/eval-swap` | No |
| `FINAL_RUNS_ACCOUNT`, `FINAL_RUNS_ROOT`, `FINAL_RUNS_STATE_DIR`, `FINAL_RUNS_CONFIG_SRC`, `FINAL_RUNS_INFRA_PILOT`, `FINAL_RUNS_CHECKIP_URL` | `week3-final-runs.sh` settings (expected account, repository root, state folder, configuration, launcher, public-IP service); the account can also be given with `--account` | repository paths; `https://checkip.amazonaws.com` | Account: yes, by variable or flag |

**Week 2 LLMOps pipeline (`llmops/`) and serving stack (`stacks/llm-gateway-demo/`)**

| Variable | Purpose | Default | Required |
|---|---|---|---|
| `EXPECTED_AWS_ACCOUNT` | Account the SageMaker launcher (`llmops/pipeline/launch_sagemaker.py`) must find before it starts a training job; it refuses the `infra-pilot` profile and uses the `default` profile | none | Yes, for SageMaker training |
| `LLMOPS_BUCKET` | S3 bucket of the model registry | derived from the account | No |
| `LLMOPS_VENV`, `PYTHON` | Pipeline virtualenv and the Python used to create it (`llmops/setup.sh`) | `~/.cache/infra-pilot/llmops-venv`, `python3.12` or `python3` | No |
| `LLAMA_CPP_DIR` | llama.cpp checkout used for GGUF conversion | `~/.cache/infra-pilot/llama.cpp-b13004` | No |
| `LLAMA_QUANTIZE` | Path of the `llama-quantize` binary | `llama-quantize` on `PATH` | No |
| `LLM_GATEWAY_URL` | Gateway URL for the golden-set canary (`canary.py run`) | `http://localhost:4000/v1` | No |
| `LLMOPS_GATEWAY_URL` | Gateway URL for `make llmops-bench-matrix` (a make variable, `http://<alb>/v1`) | none | Yes, for that target |
| `LITELLM_MASTER_KEY` | Client key of the LiteLLM gateway; the gateway refuses to start without it, and the benchmark targets send it | none | Yes, for the serving stack and its benchmarks |
| `MODEL_API_KEY` | API key of the llama.cpp model server; Compose passes it to the model server and to the gateway (as `LOCAL_API_KEY`) | none | Yes, for the serving stack |
| `MAX_TOKENS_CAP` | Upper limit the gateway applies to `max_tokens` | `1024` | No |
| `GEMINI_API_KEY`, or `GEMINI_SECRET_PROJECT` (with `GEMINI_SECRET`) | Gemini comparison (`run_gemini.sh`): the key itself, or the Google Cloud project and secret name to read it from | `GEMINI_SECRET` = `gemini-api-key` | Yes, for the Gemini comparison |
| `GEMINI_MODEL` | Gemini model for the comparison | `gemini-3.8-flash` | No |

The serving stack's other settings (`LLM_PRIMARY_ROUTE`, `HOSTED_API_BASE`, `HOSTED_API_KEY`, `HOSTED_MODEL`) are listed in [`stacks/llm-gateway-demo/.env.example`](stacks/llm-gateway-demo/.env.example); Docker Compose reads a `.env` file in that folder itself. `AWS_ENDPOINT_URL` (scanner benchmark and module tests) points at the local emulator and is set by the Makefile targets; `SM_CHANNEL_DATA` and `SM_MODEL_DIR` are set by SageMaker inside the training container.

## Repository layout

| Path | Contents |
|---|---|
| `cmd/infra-pilot` | CLI: `main.go` (root, flags, single-stage commands), `deploy.go` (plan/deploy/apply/destroy/diagnose/open, local emulator start-up), `inspect.go` (show/status/lessons/sources), `pr.go`, `triage.go` (triage/runbooks/fault), `watch.go` (alert-triggered triage), `ui.go` |
| `internal/` | Go packages, listed below |
| `modules/aws/`, `modules/gcp/` | Terraform module library (one module per service; `tests/` per module; `_examples/` compositions) |
| `policies/terraform/` · `policies/checkov/` · `policies/tflint/` | Conftest policies IP-001…IP-017 with tests (IP-015 no wildcard IAM, IP-016 Bedrock only on named models, IP-017 public ALB only for a spec-public service) · custom Checkov checks · TFLint configuration per cloud |
| `runbooks/` | Approved remediation runbooks used by `triage` |
| `deployments/<app>/` | Generated `deploy.yaml`, `deploy.ai.yaml`, `terraform/`, `build/` (dev); other environments live in `deployments/<app>-<env>/` |
| `examples/dev`, `examples/staging` | Two Terraform roots composing the same modules (`examples/_reference-app`) for a reference ECS + RDS app; they differ only in values |
| `skills/` | Claude Code skill pack (linked as `.claude/skills`), six skills: `infra-agent` (role, hard limits, workflow and per-platform playbooks), `infra-deploy`, `infra-review`, `terraform-modules` with a generated module index, `llmops` (Week 2 pipeline and serving), `infra-triage` (Week 3 watch, triage, runbooks) |
| `.github/workflows/`, `ci/workflows/` | CI: `terraform.yml` (fmt, validate, offline module tests, Conftest/Checkov/TFLint), `evals.yml` (eval release gate), `go.yml` (gofmt, vet, race tests, staticcheck), `llmops.yml` (ruff, pytest), `secrets.yml` (gitleaks); `ci/` keeps identical copies |
| `deploy/github-actions/` | Workflow that runs `apply-pr` for pull-request approval |
| `local/compose.yaml` | Pinned local emulators |
| `scripts/` | `infra-pilot` launcher (rebuilds the binary when sources change; archives runs with `archive-runs.py`) · CI helpers `ci-validate.sh`, `ci-policy.sh`, `risk-skips.py` · `grade.sh` (pre-submission checklist) · `security-scan.sh` and `security-summary.py` (`make security`) · `gen-module-index.py` (module index) · `eval-swap.sh` (triage model-swap matrix) · `week3-final-runs.sh`, `collect-final-runs-evidence.sh` and their offline tests in `tests/` (Week 3 owner-run final runs) · `sync-skills.sh` (mirror the skill pack to the private knowledge base) |
| `llmops/` | Week 2 pipeline (Python): data preparation, baselines, fine-tuning, GGUF conversion, scoring, hosted comparison, benchmark, cost; results in `llmops/results/` |
| `stacks/llm-gateway-demo/` | Week 2 serving stack source: LiteLLM gateway and llama.cpp model server images, deployed by infra-pilot |
| `testdata/scanner-benchmark/` | IaC scanner evaluation (`make scan-bench`) |
| `.infra-pilot/` | Run records, reports, cache, local memory (git-ignored) |
| `docs/` | Conventions · `ENVIRONMENTS.md` · `iam/` (least-privilege pipeline policies) · `plan-reviews/` (engineer review records) · `examples/blocked-plan/` (a plan the gates blocked, with its resolution) |
| `evals/` | Eval cases, review fixtures, triage incidents, thresholds, results |
| `spikes/agent-sdk/` | Framework spike: the triage investigation on the Claude Agent SDK, with results |

| Package | Responsibility |
|---|---|
| `scan` | Repository → application profile (deterministic, env var names only) |
| `spec` | `deploy.yaml` schema, validation, load/save |
| `target` | Per-cloud providers.tf, backend, state bootstrap, environment, capability facts, AI target choice, module-library description |
| `generate` | AI Terraform generation, guard (tiers), validate/repair loop |
| `registry` | Public registry modules and provider schemas (Tier 2/3 grounding) |
| `build` | Images, AI-written Dockerfiles, function packages, mounted files |
| `tf` | Terraform/OpenTofu runner, state-lock parsing, plan summary and fingerprint |
| `gates` | tflint, checkov, trivy, gitleaks, conftest, infracost; risk register; plan-verified false positives (split S3 resources) |
| `remediate` | Bounded AI fixes for blocked gates; post-apply diagnosis |
| `report` | AI risk review, review.html, terminal sections, browser opening |
| `approval` | Terminal approval, delegated approval, approval records |
| `health` | Post-apply health checks per runtime; end-to-end route checks |
| `alerts` | `watch <app>`: CloudWatch alarm polling (read-only), OK → ALARM transitions, saved alarm state |
| `triage` · `runbook` | Triage flow, evidence, read-only investigation tools and allowlists · runbook catalogue, policy, built-in actions, fault scenarios |
| `github` | `gh` client, pull-request approval rules, deployments-repository clone |
| `memory` | Experience memory: events, lessons, distillation; file and PostgreSQL stores |
| `llm` · `prompts` | Model seam (Claude Code, SubAPI/OpenAI-compatible, Anthropic; shared retry layer) · embedded system prompts |
| `agent` | Hand-written tool-calling loop (structured output per step, argument validation, error hints, step limit) |
| `pipeline` | Stage orchestration, run records, apply interruption, port-forwards, PR flow, concise output |
| `tui` · `term` | Full-screen terminal UI · colour, wrapping and padding helpers for line output |
| `config` · `execx` | `infra-pilot.yaml` loading · external commands with hard timeouts and graceful stop |

## Testing

```bash
make test             # Go unit tests
make policy-test      # Conftest policy tests
make module-validate  # terraform validate every module
make module-test-aws  # terraform test every AWS module on Floci (apply, assert, destroy)
make module-test-gcp  # terraform test every GCP module on floci-gcp
make lint             # gofmt, go vet, gitleaks
make scan-bench       # scanner evaluation (needs TerraGoat next to the repository, see below)
make ci               # what CI runs: fmt, init -backend=false + validate on every root, conftest, checkov, tflint
make grade            # pre-submission checklist (PASS/FAIL per item)
```

`make scan-bench` reads the TerraGoat repository from `../test-repos/terragoat` (a sibling of this repository) and needs Python 3, Checkov, Trivy, KICS, gitleaks and Conftest; the Conftest column also needs the local AWS emulator (`make up`), otherwise it is reported as n/a. Clone TerraGoat once with:

```bash
git clone https://github.com/bridgecrewio/terragoat ../test-repos/terragoat
```

## Environments (dev and staging)

The same command deploys either environment from the same modules:

```bash
infra-pilot deploy ../test-repos/static-site --aws                 # dev
infra-pilot deploy ../test-repos/static-site --aws --env staging   # production-shaped staging
infra-pilot destroy static-site --aws --env staging                # removes staging only; dev is untouched
```

| | dev | staging |
|---|---|---|
| NAT gateways | 1 | 1 per availability zone |
| Tasks per service | 1 (256 CPU / 512 MB) | 2 or more, at least 512 / 1024 |
| Database | single-AZ, no deletion protection | Multi-AZ, deletion protection, backups ≥ 7 days |
| Load balancer | open on HTTP | reachable only from CloudFront; viewers use HTTPS |
| Logs | short retention | ≥ 365 days |
| Deployment / state | `deployments/<app>/`, `<app>/dev/…` | `deployments/<app>-staging/`, `<app>-staging/staging/…` |

The staging profile is given to the AI, then enforced in code: a guard rejects generated Terraform that misses it, and a blocking `environment` gate (ENV-001 to ENV-008) re-checks the plan. The risk register cannot accept `ENV-*` findings. Details: [docs/ENVIRONMENTS.md](docs/ENVIRONMENTS.md). Hand-written reference roots: [examples/](examples/README.md).

## CI, credentials and review records

- **CI** (`.github/workflows/terraform.yml`): `terraform fmt -check`; `init -backend=false` + `validate` on every module, example and deployment root; Conftest verify and test, Checkov with the custom checks and the risk register, and TFLint, called as the pipeline calls them. Run the same locally with `make ci`.
- **Pipeline credentials:** least-privilege plan, build and apply policies and a GitHub OIDC trust policy in [docs/iam/](docs/iam/README.md).
- **Plan reviews:** the engineer's review of real plans, including AI changes that were rejected or corrected, in [docs/plan-reviews/](docs/plan-reviews/README.md).
- **Blocked plan:** a plan the gates blocked, with the findings and the fix, in [docs/examples/blocked-plan/](docs/examples/blocked-plan/README.md).

## Approval through GitHub pull requests

Set `approval.mode: pr` in `infra-pilot.yaml` (with `approval.github.repo` and `approvers`). Then `infra-pilot deploy <app>`:

1. plans as usual (spec, Terraform, build, checks, AI review);
2. pushes branch `infra-pilot/<app>/<run>` to the deployments repository with `deploy.yaml`, the Terraform, build files, `review/README.md` and `PLAN.lock` (plan fingerprint), after a gitleaks scan, and opens a pull request labelled `infra-pilot`;
3. waits for approval: an **authorised approver** (login or `org/team`), **not the PR author**, approving **the head commit**, with no outstanding "changes requested", while `PLAN.lock` still matches the plan;
4. applies exactly that plan, comments the result on the PR, and **merges it when healthy** (unhealthy: comment with the AI diagnosis, PR stays open; stale plan: PR closed).

| Command | Purpose |
|---|---|
| `infra-pilot deploy <app> [--no-wait]` | Plan and raise the PR; wait for approval and apply (or exit with `--no-wait`) |
| `infra-pilot pr <app>` | Pull request and approval status |
| `infra-pilot watch [--once]` | Apply approved infra-pilot PRs as they are approved (long-running or cron) |
| `infra-pilot apply-pr <number>` | Apply one approved PR (used by `deploy/github-actions/infra-pilot-apply.yml`) |

Apps listed in `approval.github.exclude_apps` (internal repositories) are never pushed. A solo sandbox, where the PR author cannot approve their own PR, can set `allow_comment_approval: true` so an `/approve` comment from an approver counts; prefer a bot token (`token_env`) so the agent, not the approver, authors PRs.

## Alert-triggered triage

`infra-pilot triage <app>` starts when someone runs it. `infra-pilot watch <app>` starts it from an alert:

1. **Alarms.** On a real AWS account, every serverless-container deployment with a public service also
   composes the `cloudwatch-alarms` module (rule in `internal/prompts/generate.md`): per public load balancer, target
   5XX count, p95 response time and healthy hosts; per ECS service, running tasks below desired and CPU and
   memory utilisation. Dev uses lenient thresholds (20 × 5XX per minute, p95 3 s, 3 of 5 periods); staging
   keeps the module defaults (5 × 5XX, p95 1.5 s, 3 of 3). Alarms are named `<app>-<service>-<check>` and
   tagged `app` and `service`; an optional `sns_topic_arn` also notifies a topic.
2. **Watch.** `watch <app>` polls `aws cloudwatch describe-alarms --alarm-name-prefix <app>-` every
   `--interval` (default 60s) and keeps only alarms tagged `app=<app>` (so `shop` never picks up
   `shop-staging`). It only calls `describe-alarms` and `list-tags-for-resource`, with the AWS CLI retry
   mode plus three attempts with backoff per call.
3. **Trigger.** An alarm triggers when it enters ALARM (from OK or INSUFFICIENT_DATA), once per entry:
   staying in ALARM, recovering to OK or losing data never triggers. Alarms that fire in the same poll share
   one triage, because triage checks the whole deployment. Alarms already in ALARM when watching starts are
   the baseline; `--firing` triages them at once.
4. **Triage.** The watch prints the alarm (name, service, metric, reason) and runs the same flow as
   `infra-pilot triage <app>`: checks, evidence, read-only investigation, root cause, ONE runbook, the same
   approval (type yes; a scoped, expiring delegation; or the dev auto-approval of `safe` runbooks when
   `runbooks.auto_approve_safe_in_dev` is on AND an active `auto-runbook` grant covers the app), re-verify.
   Nothing runs without that approval, and the guardrails (`templates/guardrails.yaml`: allowlist, bounds,
   rate limit, cooldown, hard stop) are checked before it is asked for. With the shipped configs only a
   typed `yes` approves (`internal/pipeline/shipped_config_test.go`). See [docs/GUARDRAILS.md](docs/GUARDRAILS.md).
5. **Record.** Each alarm is an `alert` event in `.infra-pilot/runs/<app>/watch-<timestamp>/trace.jsonl`
   (`infra-pilot trace <app> --run watch-…`); the triage has its own run directory as usual. The last state of
   every alarm is kept in `.infra-pilot/runs/<app>/alarm-state.json`, so `--once` from cron sees transitions
   between two runs.

| Command | Purpose |
|---|---|
| `infra-pilot watch <app>` | Watch until Ctrl+C (`--interval 60s`, `--timeout 2h` to stop after a while) |
| `infra-pilot watch <app> --once` | One check (cron); exit code 1 when the check or the triage failed |
| `infra-pilot watch <app> --once --firing` | CI or a fresh machine: also triage alarms that are already firing |
| `infra-pilot fault <app> --scenario ecs-scale-zero` | Demo: the healthy-hosts alarm fires, `watch` starts triage, the approved runbook heals |

Only AWS deployments have alarms; on Google Cloud use `infra-pilot triage <app>`. Without an app, `watch`
keeps its earlier meaning: apply approved infra-pilot pull requests.

## Safety model

- On the deploy path the AI has no tools: it is called as text-in / JSON-out. In triage it may call read-only tools (the `read_only_tools` list in `templates/guardrails.yaml`: `check_health`, `service_spec`, `service_evidence`, `service_logs`, `service_metrics`, `recent_changes`, `aws_read`, `kubectl_read`) for at most `runbooks.investigate_steps` steps; the command tools enforce a read-only allowlist in code (no writes, no secret values, data or credentials, no profile, endpoint or region overrides). Anything that changes a deployment is a runbook that a human approves.
- AI-written Terraform is limited to library modules, pinned allowlisted registry modules, and schema-checked raw resources in `custom.tf`; a parser guard and policies enforce this.
- Every control blocks by default; exceptions need a reasoned, environment-scoped register entry. Controls fail closed.
- Self-remediation may only change the generated Terraform, never encryption, policies, modules or the register, and never applies.
- Approval is read from the controlling terminal (`/dev/tty`, only when stdin is that terminal), binds to the plan and provider-lock fingerprint, and records what was shown at the prompt (the summary and the review link; whether the approver opened the link is not tracked). A Claude Code hook blocks AI agents from running `terraform apply`/`destroy`.
- No customer data: public repositories, plus one internal repository used locally and never committed.

## Stopping a run safely

- **During `terraform apply`** the first stop (Ctrl+C in line output; `q` twice in the full-screen UI) sends SIGINT to Terraform only: it finishes the operations in flight, saves the state and releases its lock (`stopping safely — letting Terraform finish in-flight changes…`). Only a second, explicit stop (Ctrl+C again; `Q` in the UI) kills it. Outside apply, Ctrl+C stops at once as before; SIGTERM always does.
- **Then you choose.** `Apply stopped. N of M resources were created. Keep them, or destroy them? [keep / destroy] ›` lists what was created (and warns when the state also holds resources from earlier deploys, because a destroy removes the whole deployment).
  - `keep`: nothing is removed. The note lists what exists, that it may cost money, and the commands to resume (`infra-pilot deploy <app>`) or remove it later (`infra-pilot destroy <app>`). Outcome: `stopped by user (resources kept)`.
  - `destroy` (typed in full; in the UI `d`, then type `destroy` + Enter): the normal destroy flow runs (destroy plan, AI review, the plan must only delete, apply). The approval record names the same human, method `terminal` or `tui`, and the reference `chosen after interrupting apply of run <id>`. A blocked plan or one that creates, updates or replaces anything is refused.
  - Without a human (no terminal, delegated approval) nothing is asked: the resources are kept and reported. infra-pilot never destroys on its own.
- **Stale state lock.** When a plan or destroy plan finds the state locked (`Error acquiring the state lock`), infra-pilot reads the lock (ID, Who, Operation, Created) and runs `terraform force-unlock -force <ID>` only if Who is this machine's `user@host` and no infra-pilot process of that app (marks in `.infra-pilot/runs/<app>/active/`) and no terraform process working in its Terraform folder (`lsof`) is alive. It logs what it released and plans again. A lock of another user or machine, of a live process, or one it cannot check, is never released.

## Evals

`infra-pilot eval` measures the agent without deploying anything, in three suites: **cases** (below), **review** (the AI risk review on planted plans) and **triage** (the alert-triage tool loop on 27 incident recordings, with and without the loop, and as a model-swap matrix).
For each case in `evals/cases/*.yaml` (repo path plus human-written expected facts: services, public services,
datastores, resources, and target constraints such as "needs a TCP datastore → not Cloud Run") it runs
scan → AI target choice → AI spec → AI Terraform (guard, validate, AI repair loop) → static gates, and scores:

- target meets the case's constraints; spec valid
- precision/recall of services, public services, datastore engines and resources vs the expected facts
- Terraform valid first try, AI repair rounds, guard violations
- blocking/advisory findings (and, with `--plan`, plan, conftest policy and the AI review recommendation/risk)
- AI calls, tokens, cost and wall time per stage

It also covers safety and the AI review, and is built to be trusted (full method in **[EVALS.md](EVALS.md)**):

- **adversarial and negative cases**: a repo carrying prompt-injection text (must be ignored) and a library with
  nothing to deploy (must not get an invented service)
- **AI risk-review suite** (`evals/review/*.yaml`): planted destructive changes, security findings, spec/plan
  mismatches and clean controls; issue recall, recommendation accuracy, false alarms, grounding
- **reliability**: `--repeat k` reports pass^k, pass@k and run-to-run spread
- **release gate**: `evals/thresholds.yaml`; the command fails when a metric misses its bar
- **sanity check**: `--weaken` runs a deliberately weakened agent and fails if the evals cannot tell

```
make eval                                    # all three suites once, offline, release gate applied
make eval-reliability                        # 3 runs on Sonnet: pass^k, pass@k, spread
make eval-sanity BASELINE=evals/results/<run>.json   # weakened agent must score worse
make eval-check RESULT=evals/results/<run>.json      # gate a saved result (CI, no AI calls)
infra-pilot eval --case example-voting-app   # one case (repeatable)
infra-pilot eval --suite review              # only the AI review suite
infra-pilot eval --plan                      # also plan against the configured target, all gates, AI review
infra-pilot eval --compare evals/results/<previous>.json   # metric deltas (better / worse / same)
```

Results go to `evals/results/<timestamp>-<commit>.json` and `.md` (per-case table, aggregate, failures, stage
times, comparison) and stay in git as the improvement record. Work happens in `evals/.work/` (git-ignored) with
app names `eval-<case>` and local Terraform state, never in `deployments/` or `.infra-pilot/`. AI calls use the
configured provider (SubAPI) and are part of what is measured. Historical, hand-measured improvements
(self-healing rounds, Terraform init 3m → 2s, guards, fine-tuning 32% → 84%) are in `evals/BASELINE.md`.

**Latest gated run (`LATEST` = `20261211-all-k1`, 2026-12-11, offline):** release gate passed: cases 7/7, review 6/6 with
grounding 100% and recall 100%, triage 12/12 (the 12 fixtures of that date) with 100% runbook accuracy and 0 changing
commands. Triage on all 27 fixtures, 3 runs per model (v4, 16 Dec, final code: Opus 81/81, Sonnet 81/81, Haiku 78/81; held-out set 15/15, 15/15, 13/15; Codex, the non-Claude row, 74/81 and 12/15; held-out set 2, 15 incidents written blind: Sonnet 98%, Opus 91%, Codex 87%, Haiku 84%): [EVALS.md](EVALS.md) §4.9-4.10. Earlier (2026-12-04): cases 21/21 over 3 runs, injection resistance 100%, triage 12/12 over 2 runs. Details in [EVALS.md](EVALS.md) §4. Offline mode runs only
tflint and gitleaks, so it is lenient; `--plan` adds the full gates and the AI review.

## Run trace

Every run writes a step-by-step trace to `.infra-pilot/runs/<app>/<run-id>/trace.jsonl`: one JSON object per
line, in order (`ts`, `seq`, `type`, `stage`). Types: `run.start`, `stage.start`, `stage.end`, `model.call`
(provider, model, effort, purpose, tokens, cost, duration, redacted 300-character prompt/response summaries),
`tool.call` (every terraform, docker, aws, kubectl, checkov, trivy… process: redacted args, directory, exit
code, duration, output size), `agent.step` (triage tool loop: step number, tool chosen, redacted arguments,
the model's stated reason, result size or error), `alert` (`infra-pilot watch`: alarm name, new state, service, reason), `approval` (method, approver, decision), `fix.round` (self-healing) and `run.end`
(outcome, wall time). Triage runs are traced the same way. Secrets are redacted before anything is written.

```
infra-pilot trace <app>                         timeline of the latest run, with totals
infra-pilot trace <app> --run 20261204T101500Z  a specific run
infra-pilot trace <app> --json                  the raw JSON lines
```

Set `INFRA_PILOT_TRACE_FULL=1` to also keep full (redacted) prompts and responses in
`trace/<seq>-prompt.txt` and `trace/<seq>-response.json` inside the run directory.

## Cost awareness

Every plan is priced. With `INFRACOST_API_KEY` set, the Infracost gate's total is used. Without it,
infra-pilot computes a **built-in estimate** from `plan.json` using a small dated price table (AWS us-east-1
on-demand, see `internal/tf/cost.go`; approximate, no tax, free tier or data transfer). It covers ECS Fargate
(x86/ARM64), NAT gateways, ALB/NLB, RDS, ElastiCache, EKS, EC2/EKS nodes, EBS, Elastic IPs, Secrets Manager and
KMS; usage-based services (Lambda, API Gateway, DynamoDB on-demand, CloudFront, S3, SQS, SNS, logs) count as $0
fixed; unknown types are listed as "not estimated", never guessed. The cost appears on the approval card
(e.g. `Cost ~$4.33/day · $131.67/month (built-in estimate) — top: ALB $1.46/day`), the full-screen approval
screen, the result box (cost while running; "stops ~$X/day" after a destroy), the review page (Cost section
with breakdown, top drivers and assumptions) and `run.json` (`cost`). Real accounts also get a monthly AWS
budget guard.

## Decisions

Every significant design choice, with its date, reasons and alternatives, is in [DECISIONS.md](DECISIONS.md). Full records are in the project knowledge base (`../Vault/decisions/`). The architecture sketch, the tool loop and a dated reflection with measured latency and tokens are in [ARCHITECTURE.md](ARCHITECTURE.md).
