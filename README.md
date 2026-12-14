# riseup-infra: single-click BOS environments

RiseUp 2027, DevOps, Week 1: **context-aware infrastructure delivery.** A module library
and an AI agent that reads an application's repo and our modules, writes the Terraform
for an environment, checks it, and hands a person a plan review. The person approves; one
command applies exactly what was approved.

Built for **BOS v1.5** (dev and a production-shaped staging, on AWS). The same agent and
library also produced an environment for **Irona** (Vercel + Supabase), the second app.

## What BOS needs

BOS v1.5 runs today as one Docker Compose stack on one hand-built EC2 host per
environment, behind Caddy. Full map: [`docs/BOS-STACK.md`](docs/BOS-STACK.md).

| Need | Dev (like today's dev server) | Staging (shaped like production) |
|---|---|---|
| Network | VPC, one public subnet, no NAT; only 80 and 443 open | same, its own /16 |
| Compute | t4g.small (arm64) + 4 GB swap, weekdays 09:00 to 21:00 IST | t4g.medium (4 GB), always on, termination protection, 1-minute metrics |
| Data | Postgres and volumes on the encrypted root disk; daily snapshots (keep 7) | plus every 4 hours (keep 12), as prod today |
| Secrets | SSM `/bos-dev/*`; the host reads only its prefix | SSM `/bos-staging/*` |
| Who can sign in | the demo rep, dev sign-in | open question: server mode needs Google sign-in, which the bootcamp excludes |
| Alerts and cost | status, disk, memory alarms; $25 budget | same alarms; $50 budget (assumption) |

**Sandbox:** a dedicated AWS sandbox account (never BOS's account, never the client
account on the lead's laptop), region `us-east-1` like BOS today. Every AWS root refuses
any other account (`allowed_account_ids`), and the scripts refuse the `default` profile.

**Single-click** means one command per environment that plans, shows a review, waits for
a person to type their approval, and applies exactly the approved plan file. Teardown is
the same command with `down`, behind the same approval.

## Prerequisites

- Terraform ≥ 1.11 (write-only arguments), `jq`, Python 3.12
- For plans and applies only: the AWS CLI and a named profile for the sandbox account
- For the agent only: a Gemini API key (ours lives in a capped GCP project)

## Run the checks (no cloud account needed)

From a fresh clone:

```
scripts/ci-checks.sh                       # fmt + validate every module and root
python3 -m venv tools/.venv && tools/.venv/bin/pip install checkov==3.4.14
policy/run.sh --self-test                  # our rules catch a known-bad change
policy/run.sh                              # the gate: checkov built-ins + our rules
cd agent && python3 -m venv .venv && .venv/bin/pip install -r requirements.txt pytest
.venv/bin/python -m pytest -q tests        # the agent's guardrails, no model call
```

CI runs the same three jobs: [`ci/github-actions/checks.yml`](ci/github-actions/checks.yml). It is kept outside
`.github/workflows/` because the bootcamp repo has no CI and pushing workflow files needs extra GitHub
permissions; copy it to `.github/workflows/checks.yml` in a repo where it should run.
The policy gate passes: every checkov finding was either fixed or accepted by the lead
with a reason in [`policy/EXCEPTIONS.md`](policy/EXCEPTIONS.md).

## Create and tear down an environment

One time per sandbox account:

```
cp config.aws.env.example config.aws.env      # profile, account ID, region, alert emails
cd bootstrap-aws && terraform init && terraform apply -var aws_account_id=<sandbox id>
```

Then, per environment:

```
make bos-dev-plan        # plan only; the plan and its review land in evidence/plans/
make bos-dev             # plan -> review -> type "yes" -> apply that plan file
make bos-dev-down        # destroy plan -> review -> typed approval -> apply it
make bos-staging / bos-staging-down
```

Before BOS can run on a new host: fill the `manual` parameters (`terraform output
parameters_to_fill`, then `aws ssm put-parameter --overwrite`), then BOS's own deploy.
Staging has termination protection: `down` refuses until a reviewed change turns it off.

## The agent

[`agent/`](agent/): Google ADK on Gemini, with a **skill pack** in
[`agent/skills/`](agent/skills/) (role, never-do list, workflow, conventions, review
format, one file per platform). Its 13 tools read the app repo and our modules, write
only `apps/<app>/` and `envs/<app>/<env>/`, and run validate, policy and plan. There is
no apply tool. Every "never" in the skill pack is also enforced in code and tested
([`agent/tests/`](agent/tests/)).

```
cd agent
cp gemini.env.example infra_agent/.env         # then set GOOGLE_API_KEY
.venv/bin/python run.py --prompt-file prompts/bos-staging.md
.venv/bin/adk web .                            # the same agent in a browser
```

BOS staging was generated from a five-line prompt
([`agent/prompts/bos-staging.md`](agent/prompts/bos-staging.md)). What the AI got wrong
and what was corrected: [`evidence/reviews/`](evidence/reviews/), and the Irona runs in
[`agent/runs/`](agent/runs/).

## Week 2: model serving and fine-tuning (LLMOps)

An open model (Qwen2.5-1.5B-Instruct) runs behind a gateway on the BOS staging environment,
next to a version fine-tuned for one BOS job: tagging news about a rep's accounts as
**bearish**, **bullish** or **neutral** (public dataset, MIT). Results, with the comparison
against Gemini: [`llmops/results/RESULTS.md`](llmops/results/RESULTS.md). Everything is CPU
only: the sandbox has no GPU quota (DECISIONS.md D23).

```
 BOS staging host                       bos-staging-model host (c7g.2xlarge, same VPC)
 ┌──────────────────┐   :8088, only     ┌───────────────────────────────────────────────┐
 │ Brain            │──from this SG────▶│ gateway: keys, rate limits, health, metrics   │
 │ (Gemini SDK)     │  Gemini format    │   ├─▶ llama-server: base model    (127.0.0.1)  │
 └──────────────────┘                   │   ├─▶ llama-server: fine-tuned    (127.0.0.1)  │
                                        │   └─▶ Gemini API (comparison routes)            │
                                        │ gateway ─▶ CloudWatch metrics, once a minute   │
                                        └───────────────────────────────────────────────┘
                                          dashboard + 3 alarms (latency, spend, errors)
```

### Run the checks (no cloud, no GPU)

```
make llm-setup      # llmops/.venv
make llm-test       # 24 gateway tests, and RESULTS.md rebuilt from the committed raw results
```

### Bring serving up and down

BOS staging must be up (`make bos-staging`). Then:

```
make bos-staging-model           # plan -> review -> type yes -> apply (its own state)
# once: the hosted comparison's key (the capped Gemini key, see docs/CREDENTIALS.md)
aws ssm put-parameter --overwrite --type SecureString --name /bos-staging-model/GEMINI_API_KEY --value ...
make bos-staging-model-release   # upload the versioned models + gateway; start; checksum and smoke test
make bos-staging-model-bench     # quality on all 2,364 held-out rows + load at concurrency 1/4/8
make bos-staging-model-down      # teardown behind the same approval; BOS staging stays
```

### Fine-tune (Apple-silicon Mac, about 40 minutes)

`make llm-finetune` runs the pipeline in `llmops/finetune/`, every setting pinned in
`config.yaml`:

1. `download.py`: dataset and model at pinned revisions
2. `prepare.py`: drops duplicates, conflicting labels, too-short rows and **any training row
   that also appears in the held-out set**; writes `results/data-report.json`
3. `train.py`: LoRA with MLX; log and losses in `results/training/` (reasons: DECISIONS.md D26)
4. `export.py`: merge, convert base and fine-tuned to the same 4-bit GGUF, name each by
   version and content hash, write `results/model-manifest.json`. The host refuses a model
   whose sha256 doesn't match the manifest.

### How BOS would call it

The Brain speaks the Gemini API, so the gateway does too (DECISIONS.md D28). BOS changes
settings, not code:

```
BRAIN_GEMINI_BASE_URL=http://<gateway_url from terraform output>   # docker-compose.yml passes it as GOOGLE_GEMINI_BASE_URL
GEMINI_API_KEY=<value of /bos-staging-model/GATEWAY_KEY_BRAIN>        # its host role may read only that one
GEMINI_MODEL=bos-finsent-base        # env/brain.env: the Brain's engines name their model here
                                     # (and CONTEXT_*_MODEL); bos-finsent-ft only for news tagging
```

Proved from inside the running Brain container with its own SDK
(`evidence/deploys/brain-to-gateway-*.log`): both models answer in 0.1 to 0.4 s; the base
model makes a correct tool call; the fine-tuned one **no longer calls tools**, so it is a
tagging specialist, not a replacement for the Brain's model (WRITEUP.md).

### Capacity planned (and when to add a host)

Measured on one c7g.2xlarge (8 vCPU, 16 GB, $0.29 an hour), CPU only, through the gateway
(`llmops/results/RESULTS.md`; Week 3 incident inc-07 for the overload):

| Load on the fine-tuned model | Throughput | p95 latency |
|---|---:|---:|
| 1 client at a time | 10.9 requests/s | 207 ms |
| 8 at a time | **21.7 requests/s** (about 78,000 an hour) | 547 ms |
| 96 at a time (inc-07, a burst) | about 9-10 requests/s served, the rest queued | **11 to 15 s** |

- Each model server decodes 4 requests at once (`--parallel 4`). The gateway queues the rest for up to
  half the route's timeout (30 s), then answers 429. Each client key may send 600 requests a minute.
- **Planned capacity: 20 requests a second per host per model, keeping p95 under 1 second.** BOS's
  tagging volume is far below that (`llmops/results/RECOMMENDATION.md`).
- **Scale-out trigger:** the p95 latency alarm (`aws-llm-dashboard`, above 5,000 ms for 3 of 5 minutes),
  or gateway in-flight requests at the model's slot limit for 5 minutes. Either means queueing.
- **Response:** add a second serving host behind the gateway, or raise `--parallel` on a bigger
  instance. Neither is automated (single host by design, D25); the alarm pages a person.
- The p95 alarm only works because Week 3 fixed the gateway's clock to count queueing time (D42).
  Before that, inc-07's 11 to 15 s queue showed as about 0.9 s and the alarm stayed silent.

## Week 3: incident triage agent (AgenticOps)

`agentops/`: an agent that triages BOS alerts, including the Week 2 model serving. It reads logs,
metrics and recent changes, proposes a root cause with evidence and one approved runbook, and **can't
act**: a person approves and runs the fix with a separate program. Accuracy on the incident library:
[`agentops/results/EVAL.md`](agentops/results/EVAL.md) (numbers) and [`FINDINGS.md`](agentops/results/FINDINGS.md)
(the failures, one change at a time). Live end to end with the approval gate:
[`agentops/results/live-demo/`](agentops/results/live-demo/). For the BOS team: [`HANDOVER.md`](HANDOVER.md).

```
 alert ─▶ triage agent (Gemini, read-only tools) ─▶ report: hypotheses + evidence + confidence
                │ list_sources, get_containers/logs/events/host/metrics,        + proposal.json (not run)
                │ get_bos_queues/preflight/gateway/changes/alarms, list_runbooks         │
                ▼                                                                         ▼
     recorded evidence (replay)  or  a fresh read-only snapshot (live)     person: make triage-approve RUN=…
                                                                           (typed, signed, 15 min, single use,
                                                                            rate-limited, sandbox only)
                                                                                          ▼
                                                                      one fixed runbook step on the host
```

### Run the checks (no cloud, no model)

```
make triage-test                         # 32 tests: everything the agent and the gate refuse
```

### Replay a recorded incident (dry-run mode: nothing touches a live system)

```
cp agent/gemini.env.example agent/infra_agent/.env     # GOOGLE_API_KEY (the capped key, docs/CREDENTIALS.md)
make triage INC=inc-05-brain-bad-config                # report + trace in agentops/runs/<run-id>/
make triage-eval LABEL=my-round NOTE="what I changed"  # the whole library, scored -> agentops/results/EVAL.md
```

The library (`agentops/incidents/`, answer key in `catalog.yaml`): 11 faults injected and recorded
on the AWS sandbox, 4 written on real recordings. Each incident's evidence is plain JSON and logs.

### Live, and the approval gate

```
make triage-live ENVS=staging ALERT="BOS v1.5 server: preflight failed"   # snapshot now, then triage
make triage-dry-run RUN=<run-id>          # preconditions + dry run of the proposal; runs nothing
make triage-approve RUN=<run-id>          # type the run id to approve; the runbook runs and verifies
```

Every proposal, dry run, approval, refusal and action is appended to `agentops/audit/actions.jsonl`.
Runbooks: `agentops/runbooks/*.yaml` (restart_service, remove_runaway_log, redeploy_release,
reload_gateway_keys). Recording the library again: `make triage-record` (sandbox up first).

## Redactions

Run logs and Irona outputs were redacted before submission, marked `[redacted …]`: a
client's tenant on Irona, Irona's live Supabase and Trigger.dev identifiers (another team's
production), a colleague's email the agent copied in Irona run 1 (the error the
`no-personal-data` check now catches), and local home-folder paths, and the alert email address in committed plans (`<alert-email>`;
`tf.sh` now redacts it when it writes a plan). The client AWS account
behind the lead's default profile is kept out of the repo; scripts read it from the local
`config.aws.env`. Nothing else was changed.

## Layout

| Path | What it is |
|---|---|
| `modules/aws-*` | The AWS library: network, compose-host, ssm-secrets, ebs-snapshots, host-alarms, instance-schedule, github-deploy-role, budget. Each has a README with an example |
| `modules/vercel-*`, `supabase-*`, GCP modules | Irona's library, and GCP modules from the first design |
| `envs/bos/dev` | Written by hand: the reviewed reference |
| `envs/bos/staging` | Written by the agent, reviewed and corrected by a person |
| `envs/irona/dev` | Irona, written by the agent (run 3) |
| `bootstrap-aws/` | State bucket (S3, versioned, encrypted, TLS only, native lock file) |
| `policy/` | checkov runner, our rules, the bad-change fixture, exceptions, evidence |
| `scripts/aws/` | `tf.sh` (plan, up, down with the account guard and approval log), `plan-review.sh` |
| `evidence/` | Plans, approvals, reviews: everything the evaluator can't see in a cloud console |
| `llmops/` | Week 2: fine-tuning pipeline, gateway (with tests), benchmark, results |
| `envs/bos/staging-model` | Week 2: the model-serving host, gateway access and dashboard |
| `DECISIONS.md`, `LEARNINGS.md`, `WRITEUP.md` | Decision log, learning log, weekly write-up |

## Run BOS on an environment

The hosts run BOS in **local mode** (D18): `docker-compose.yml` only, the fake model, no
mail reader, synthetic Stellar Technologies data. Every BOS port listens on the host's
127.0.0.1, so nothing of BOS is reachable from the internet; Mission Control is reached
through an SSM tunnel.

```
make bos-dev-release     # bundle recipe + service snapshots -> artifacts bucket -> SSM:
                         # build, start, seed, BOS's own preflight (about 3 min when cached)
make bos-dev-tunnel      # http://localhost:5544/mc/ (needs the Session Manager plugin)
```

Sources: `BOS_RECIPE_DIR` (bos-v1.5) and `BOS_SERVICES_DIR` (the three service snapshots
Ishwarya shared, VERSIONS.txt) in `config.aws.env`. They are internal and never committed.

BOS's own preflight runs after every release and must be fully green: **10 of 10**. The
HubSpot path is out of scope (the bootcamp forbids HubSpot), so the release sets
`PREFLIGHT_HUBSPOT=false` and runs `--skip-email`, as BOS's own dev server does; Ishwarya
confirmed this on 3 Dec (D22). Any red check fails the release.

## Status (18 Dec 2026, Week 3 submitted)

Everything torn down after the Week 3 recordings and the live demo (16 Dec): no instance, disk,
address, snapshot, alarm, dashboard or parameter in any region of the AWS sandbox; left on purpose: the
state bucket, the artifacts bucket (the three model copies and release bundles, about $0.12 a month)
and the $75 budget. GCP: nothing of ours (only the $50 cap's stop-billing function and the Gemini key).
The triage agent's evaluation and demo run on recorded evidence: no cloud needed.

## Status (10 Dec 2026, Week 2)

**Everything torn down after the Week 2 runs** (DECISIONS.md D32): `make bos-staging-model-down`
and `make bos-staging-down`, both through the typed approvals; no instance, disk, address,
snapshot, alarm or dashboard left in any region. Left: the state bucket, the artifacts bucket
(the versioned model files, about $0.05 a month) and the $75 account budget. Week 2 cost about
$1.30 (`llmops/results/COST.md`).

To bring it all back:

```
make bos-staging && make bos-staging-release              # BOS staging (about 15 minutes)
make bos-staging-model && make bos-staging-model-release  # serving, no retraining needed
```

## Status (3 Dec 2026, evening, Week 1)

**Torn down to save cost.** Both environments were destroyed with `make bos-staging-down`
and `make bos-dev-down` (staging's termination protection turned off first as its own
reviewed change, and restored in code afterwards), and the one snapshot the schedule had
made was deleted. Left in sandbox `riseup-2027-sandbox` (400573394578): the state bucket,
the artifacts bucket and the $75 account budget, together under a cent a month.

To bring everything back (about 15 minutes):

```
make bos-dev && make bos-dev-release
make bos-staging && make bos-staging-release
```

Both environments run BOS in local mode on purpose (D21): staging's infrastructure is
production-shaped; its app mode stays local because server mode needs Google sign-in, the
Gmail reader and real-staff lists, all outside the bootcamp rules.

Next: the director's local eval script (`bootcamp-submit`).
