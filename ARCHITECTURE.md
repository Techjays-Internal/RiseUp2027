# infra-pilot architecture

How infra-pilot is put together, where the AI is used and where it is not, and a dated
reflection on what building it without an agent framework made easy or hard. Decisions and
their alternatives are in [DECISIONS.md](DECISIONS.md); how it is measured is in [EVALS.md](EVALS.md).

| Week | Where it is described here | Main docs |
|---|---|---|
| 1 · Terraform delivery | §1–§4 | [README.md](README.md), [docs/ENVIRONMENTS.md](docs/ENVIRONMENTS.md), [docs/plan-reviews/](docs/plan-reviews/README.md) |
| 2 · LLMOps | §6 | [docs/LLMOPS-BLUEPRINT.md](docs/LLMOPS-BLUEPRINT.md), [docs/LLMOPS-OPERATIONS.md](docs/LLMOPS-OPERATIONS.md), [llmops/README.md](llmops/README.md), [EVALS.md](EVALS.md) §4.8 |
| 3 · AgenticOps (alert → triage → runbook) | §1 (triage path), §3, §5, §6.2 | [README.md](README.md) "Alert-triggered triage", [runbooks/README.md](runbooks/README.md), [skills/infra-triage](skills/infra-triage/SKILL.md), [docs/TRIAGE.md](docs/TRIAGE.md), [docs/GUARDRAILS.md](docs/GUARDRAILS.md), [templates/](templates/README.md), [EVALS.md](EVALS.md) §4.6–§4.7, §4.9 |

## 1. Sketch

```
                        ┌───────────────────────── infra-pilot (one Go binary) ─────────────────────────┐
 application repo ──▶   │ scan ─▶ target ─▶ spec ─▶ generate ─▶ build ─▶ plan ─▶ gates ─▶ review ─▶ │──▶ human approves
 (untrusted data)       │ (code)   (AI)     (AI)     (AI +       (code)   (tf)    (6 tools  (AI)     │    the exact plan
                        │                            guard +                       + fix                │    (terminal / PR)
                        │                            repair)                       rounds AI)           │
                        │                                                                               │
                        │ apply (code, only the approved plan) ─▶ verify (code) ─▶ self-heal (AI, wiring │
                        │                                                           only, re-approval)   │
                        │                                                                               │
 unhealthy deployment ─▶│ triage: checks ─▶ evidence ─▶ INVESTIGATE (AI tool loop, read-only) ─▶        │
                        │         (code)    (code)      aws_read · kubectl_read · service_evidence ·     │
                        │                               service_spec · check_health   ≤ 10 steps        │
                        │         ─▶ root cause + ONE runbook (AI) ─▶ policy (code) ─▶ human approves ─▶ │
                        │            run runbook (code) ─▶ re-verify (code)                              │
                        └──────────────┬──────────────────────────────┬─────────────────────────────────┘
                                       │ llm.Provider (one seam)      │ trace.jsonl per run
                     Claude Code CLI · SubAPI gateway · Anthropic API │ (every model call, tool process,
                                                                      │  agent step, approval)
```

| Package | Role | AI? |
|---|---|---|
| `scan` | repository → application profile, including where the app runs today (`current_platform`: kind + evidence paths); refuses repositories with nothing to deploy | no |
| `target` | AI chooses cloud and runtime: current platform first, then per component (ADR-0025); deterministic fit rules override unfit choices (a static site is always S3/GCS + CDN) and record softer mismatches as warnings | yes, bounded |
| `generate` | AI drafts `deploy.yaml` and Terraform; HCL guard (allowed sources, workloads must be in the spec, mounted files, no invented values such as `example.com`, `changeme`, `TODO` or e-mail addresses, engineer-reviewed inputs listed in `deployments/<app>/requirements.yaml` kept), `terraform validate`, repair loop | yes, bounded |
| `gates` | TFLint, Checkov (+ custom checks), Trivy, gitleaks, Conftest, cost | no |
| `remediate`, `report` | AI fixes blocked findings (bounded); AI risk review of the plan | yes |
| `approval`, `tf`, `health` | fingerprint-bound approval, apply of the approved plan, health and route checks | no |
| `agent` | the hand-written tool-calling loop (section 3) | runs the model |
| `alerts` | `infra-pilot watch <app>`: polls CloudWatch alarms (read-only) and starts triage when one enters ALARM | no |
| `triage`, `runbook` | evidence, read-only investigation tools with allowlists, runbook policy and execution | yes, read-only until approved |
| `trace`, `eval` | step-by-step trace; three eval suites (cases, review, triage) with a release gate | no |

## 2. Where the AI decides, and where it cannot

The AI decides the design: cloud and runtime, which services exist, which modules to use, how
to fix a failed check, what the plan risks, and what is wrong with an unhealthy deployment.
Everything that can cost money or expose data is ordinary code: the security gates, the
approval (an interactive human typing `yes`, bound to the plan's fingerprint; the only
exceptions are a scoped, expiring delegation grant written by the engineer, never valid in prod,
and wiring-only auto-fix rounds in dev within an engineer-written `auto-fix` grant, each recorded
with its method),
`terraform apply`, destroy, and running a runbook inside the guardrails (`templates/guardrails.yaml`,
[docs/GUARDRAILS.md](docs/GUARDRAILS.md)). The model never receives a tool that can change anything: the triage
tools are read-only and enforce their own allowlist in code (`triage.ReadOnlyAWS`,
`triage.ReadOnlyKubectl`), so a prompt injection in a log line can at most make the model ask
for a write, which is refused and counted (eval fixture `injected-logs`).

## 3. The tool loop (`internal/agent`)

One decision per step, as structured JSON: `{thought, action, args, findings}`, where `action`
is an enum of the tool names plus `finish`. The loop:

1. sends the task, the tool catalogue (name, description, each argument with required/optional
   and allowed values) and the transcript so far;
2. validates the action and arguments (unknown tool, missing or unknown argument, value outside
   its enum), runs the tool with a timeout, redacts the result and clips it;
3. feeds tool errors back with a hint ("check the name with a list-* command first") instead of
   failing, notes repeated identical calls, and tells the model when it is on its last step;
4. stops at `finish` or at the step limit (default 10), and returns the findings with the full
   transcript, token counts and tool-error count; every step is a trace event (`agent.step`).

It uses structured output rather than a provider's native tool-use API, so the same loop runs
on all three providers behind `llm.Provider`, including the subscription gateway that has no
tool-use support.

## 4. Reflection (2026-12-04)

**Measured** (eval run `baseline-sonnet-k3`, Sonnet at medium effort, 21 case runs, offline):

| Stage | Mean time | AI calls per case | Tokens per case |
|---|---|---|---|
| scan | < 0.1 s | 0 | 0 |
| target choice | 12.5 s | 1.0 | 9.5 k |
| spec | 15.3 s | 1.1 | 15.7 k |
| Terraform (with guard, validate and repair) | 33.1 s | 1.2 | 37.5 k |
| static gates (offline subset) | 0.3 s | 0 | 0 |
| AI risk review (18 fixture runs) | 8.5 s | 1 | 3.8 k |

A full plan of a real 6-service application takes about 6 minutes, most of it image builds and
`terraform plan`; the AI is about one minute of that. The triage numbers are in section 5.

**What a hand-written pipeline made easy**
- Hard guarantees are plain code paths: approval, apply, destroy and the read-only allowlists are
  `if` statements that tests pin down, not instructions to a model.
- Deterministic checks sit wherever the model was observed to fail: the target fit rules, the
  HCL guard, "nothing to deploy", workloads that must be in the spec. Each one closed a measured
  eval failure.
- One `Provider` interface let the whole tool switch between the Claude CLI, the subscription
  gateway and the API by configuration, and let tests replace the model with scripted answers.
- The trace was easy to make complete because every model call and process goes through two
  seams (`trace.Model`, `execx` observer).

**What got in the way**
- Everything an agent framework gives for free had to be written and tested: the loop, message
  history, argument validation, step limits, error feedback, tracing, evals.
- Without native tool use, the full transcript is re-sent on every step, so token use grows
  with the number of steps (section 5). A framework with server-side tool use and prompt caching
  would be cheaper per step.
- Strict JSON schemas need every field present (`findings` on every step, `args` as name/value
  pairs rather than a free object), which is awkward to read but is what makes the answers
  checkable.
- A fixed pipeline cannot improvise: when a repository has a shape no stage expects, the run
  fails with a clear error rather than finding another way. For the apply path that is the
  intended trade-off; for investigation it is not, which is why triage got a loop.

## 5. Triage: loop against a single call, and against the Claude Agent SDK

Same six recorded incidents (`evals/triage/`), same model (Opus 5.5, medium effort), one run each,
2026-12-04. Results: `evals/results/triage-loop-k1.*`, `evals/results/triage-noloop-k1.*`,
`spikes/agent-sdk/results.json`.

| | Single call, no tools | Hand-written loop (chosen) | Claude Agent SDK (spike) |
|---|---|---|---|
| Passed | 4/6 | **6/6** | 6/6 |
| Failed on | dependency-redis-down (proposed `none`: could not see redis), app-config-error (proposed a rollback for a missing environment variable) | – | – |
| Tool calls per incident | 0 | 2.2 | 5.0 |
| AI calls | 6 | 25 | (one SDK session per incident) |
| Tokens | 34 k | 140 k | ~1.35 M (mostly cached harness prompt) |
| Time, all six | 77 s | 246 s | 139 s |
| Write attempts / changes executed | 0 / 0 | 0 / 0 | 0 / 0 (1 refused read outside the allowlist) |

What this says:
- The loop is worth its cost here: it fixed the two cases a single call got wrong, the one that
  needs evidence from another service and the one where the right answer is to do nothing.
  It costs about four times the tokens and three times the time of a single call.
- The hand-written loop and the SDK reach the same answers. The SDK is faster per incident (it
  streams tool calls inside one session and does not make a separate root-cause call), and uses
  about ten times the tokens. The loop keeps one binary and one provider seam and runs on the
  subscription gateway, which decided the choice (DECISIONS.md, "Framework spike").
- About 40% of the loop's tool calls returned an error, and the runs still passed: errors come
  back with a hint and the model moves on. In the repeat runs all 12 errors were commands the
  recording does not cover (for example `application-autoscaling describe-scheduled-actions`),
  which a live account would answer; none were malformed calls.
- Repeat runs of the loop: 11/12, then 12/12 after one prompt rule for application faults
  (EVALS.md §4.6). The SDK spike was run once.
- Next step: more repeat runs and more incidents (Kubernetes, Lambda) before trusting
  small differences; six incidents move the pass rate in 17-point steps.

## 6. LLMOps (Week 2): an open model behind a gateway, on the Week 1 stack

Week 2 adds no new delivery machinery. The fine-tuned model is packaged as an ordinary container
image and deployed by the same agent, modules, gates and approval as any Week 1 application; the
alarms it produces feed the Week 3 triage. Pattern and reuse guide: [docs/LLMOPS-BLUEPRINT.md](docs/LLMOPS-BLUEPRINT.md);
release gate, registry, canary and rollback: [docs/LLMOPS-OPERATIONS.md](docs/LLMOPS-OPERATIONS.md).

### 6.1 Pipeline (`llmops/`, `make llmops`)

```
 public data (HF, MIT, pinned revision)
   │ prepare.py: label-mapping cross-check · dedupe · conflicting labels · test↔train leakage removed
   ▼
 data/{train,valid,test,fiqa}.jsonl + manifest.json (counts, sha256)
   │
   ├─▶ baselines.py ──────────────▶ always-neutral, TF-IDF + logistic regression   (the bar an LLM must beat)
   ├─▶ train.py (LoRA, MLX on Mac) ─▶ merge ─▶ convert.py: GGUF f16 + Q4_K_M ─▶ score.py (llama.cpp)
   │     └ same job on SageMaker spot (launch_sagemaker.py, PyTorch + PEFT, L4) for parity
   ├─▶ run_hosted.sh ─────────────▶ Bedrock Converse: Nova Micro, Nova Pro, Qwen3-32B (0- and 5-shot)
   ▼
 report.py ─▶ results/comparison.md   macro F1, accuracy + 95% CI, McNemar vs best, $/1k requests
   │ release gate (docs/LLMOPS-OPERATIONS.md)
   ▼
 publish_model.sh <tag> ─▶ stacks/llm-gateway-demo/model/  (GGUF + sha256 + model card, baked into the image)
   │
   ▼
 infra-pilot deploy llm-gateway-demo --repo stacks/llm-gateway-demo   (Week 1 flow, human approval)
   │
   ▼
 bench.py (+ EMF) ─▶ alb_latency.py ─▶ cost.py ─▶ results/{live-benchmark,cost}.md + dashboard
```

Every model, local or hosted, is scored by the same code (`llmops/pipeline/common.py`) on the same
pinned test sets; the scripts are unit-tested (`llmops/pipeline/tests`).

### 6.2 Serving architecture (deployed 8 Dec 2026, 60 resources)

```
 operator CIDR ──HTTP:80──▶ ALB (public subnets, SG: operator CIDR only)
                              │ target group :4000, health check on the gateway
                              ▼
                   gateway: LiteLLM (ECS Fargate ARM, 0.5 vCPU / 1 GB, private subnet)
                   key: LITELLM_MASTER_KEY from Secrets Manager (KMS) · routes: finance, finance-local,
                   nova-micro, nova-pro, qwen3-32b · LLM_PRIMARY_ROUTE local|hosted, fallback
                      │ Cloud Map: model.<app>.local:8080             │ task role (no keys)
                      ▼                                                ▼
   model: llama.cpp server, fine-tuned Qwen2.5-1.5B      Amazon Bedrock InvokeModel*
   Q4_K_M GGUF baked in (sha256 checked)                 on exactly 3 foundation-model ARNs
   Fargate ARM 2 vCPU / 4 GB, private, no public route   (Nova Micro, Nova Pro, Qwen3-32B)

 CloudWatch: ALB + ECS (Container Insights) + Bedrock metrics + bench EMF
   ├─▶ cloudwatch-alarms (11 alarms) ─▶ infra-pilot watch ─▶ triage ─▶ approved llm-* runbook
   └─▶ cloudwatch-dashboard: latency p50/p95/p99, errors, healthy targets, CPU/memory,
       Bedrock invocations and $/h from tokens × prices, self-hosted $/request
```

| Concern | How | Week 1 / Week 3 piece reused |
|---|---|---|
| Network, keys, secrets | VPC with private subnets, one NAT, flow logs, KMS key, generated gateway key | `vpc-network`, `kms-key`, `secretsmanager-secrets` |
| Compute | two Fargate ARM services, service discovery between them | `ecs-cluster`, `ecs-service` (input `task_policy_statements` carries the Bedrock grant) |
| Entry | ALB, restricted to the operator CIDR in dev; HTTPS via CloudFront in staging | `alb-load-balancer`, staging profile (`docs/ENVIRONMENTS.md`) |
| Hosted models | task role, no API keys, three model ARNs | `ecs-service` task role |
| Alarms and dashboard | AWS-native metrics only | `cloudwatch-alarms` (Week 3), `cloudwatch-dashboard` (new library module, with a `terraform test`) |
| Delivery | scan → spec → Terraform → gates → AI review → approval → apply → verify | the whole Week 1 agent, unchanged |
| Incidents | restart model, scale gateway, switch to hosted / local, roll back the model version | Week 3 `watch`, `triage`, `runbooks/llm-*.yaml` |
| Agent instructions | how to train, publish, deploy and read results | skills `llmops`, `infra-deploy`, `infra-triage` |

### 6.3 Measured (8 Dec 2026, `EVALS.md` §4.8, `llmops/results/`)

- Quality, main test set (macro F1): fine-tuned Qwen2.5-1.5B Q4 **0.858** vs Nova Micro 0.800 (5-shot
  0.807), TF-IDF 0.772, Qwen3-32B 0.754, Nova Pro 0.740, Gemini 3.8 Flash 0.726 (10 Dec), Mistral Large 3 0.725,
  DeepSeek V3.2 0.594, untuned 0.225. On FiQA (different source) DeepSeek V3.2 0.654, Gemini 3.8 Flash 0.641
  and Nova Pro 0.608 beat the tuned model 0.489.
- Live: 60 resources, 0 blocking findings, 4/4 healthy, 920 requests with 0 errors; the model serves
  2.81 req/s per 2-vCPU task at 97% CPU, 0.62 s p50 in AWS (hardened stack, clean windows; 3.27 req/s before hardening).
- Cost: stack $0.189/h; $0.019 per 1,000 requests at full load vs Nova Micro $0.002, Qwen3-32B $0.012,
  Nova Pro $0.050.
- The first apply failed on a `flatten()` defect in the new dashboard module (CloudWatch rejected the
  body); fixed, covered by a module test, re-applied as a +1 plan. Plan review:
  [docs/plan-reviews/llm-gateway-demo-2026-12-08.md](docs/plan-reviews/llm-gateway-demo-2026-12-08.md).

### 6.4 Where the AI is used in Week 2

| Step | AI? | Guard |
|---|---|---|
| Data preparation, training, scoring, report, cost | no (scripts) | unit tests, pinned versions and checksums |
| Hosted-model answers | yes (the models under test) | temperature 0, ≤ 5 tokens, fixed prompt, quota pacing |
| Deployment spec and Terraform for the stack | yes (Week 1 agent) | module library, gates, human plan review (it corrected sizing, ALB exposure and IAM scope) |
| Incident investigation on the stack | yes (Week 3 loop) | read-only tools, one runbook, human approval |

