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

## Redactions

Run logs and Irona outputs were redacted before submission, marked `[redacted …]`: a
client's tenant on Irona, Irona's live Supabase and Trigger.dev identifiers (another team's
production), a colleague's email the agent copied in Irona run 1 (the error the
`no-personal-data` check now catches), and local home-folder paths. The client AWS account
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

## Status (3 Dec 2026, evening)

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
