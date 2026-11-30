# devops-infra-bos-deploy

Context-aware infrastructure delivery for BOS (bos-v1.5). It provides two independent BOS environments in a personal
AWS sandbox, **dev** (cheap, like today's dev server) and **staging** (shaped like production), built from one
Terraform module library. Each environment is deployed and torn down with one command. Plan review, policy gates and a
typed human approval are built into every run, and an AI agent skill pack writes and explains the Terraform but can
never apply it.

This is a self-contained project in its own folder inside the `bos-v1.5-bootcamp` repo folder. It is the **one
infrastructure project** for BOS: it grew out of the Week 1 `infra/` folder, which was consolidated into it on 4 Dec
2026 (D57; Week 1 history, decisions D1–D29, learning log, agent-generated staging and plan review in [evidence/week1/](evidence/week1/)). It depends on nothing outside its folder except reading BOS
through `BOS_REPO_DIR` (default `..`). See [DECISIONS.md](DECISIONS.md) D30 for what changed.

**Status (4 Dec 2026), each with evidence in [evidence/deployments/](evidence/deployments/):**
- **Staging was deployed for real into the sandbox:** `make up-staging` created 75 resources and built the BOS images
  on CodeBuild into ECR. The host pulled them, BOS's own preflight passed 10 of 10, and Mission Control answered
  HTTP 200 over HTTPS.
- **Dev was deployed (78 resources) with BOS running, then torn down** (78 destroyed).
- **Everything that needs no cloud account runs from a fresh clone:** `make validate` (19 checks) and
  `make policy-check`.

What I tried, what worked and what I'd warn about: [WRITEUP.md](WRITEUP.md).

> Internal TechJays bootcamp material: keep it private. The BOS repository is read in place (`BOS_REPO_DIR`), never
> copied in. Nothing here touches the BOS AWS account or the `bos` profile.

## Contents

- [Architecture](#architecture)
- [Layout](#layout)
- [Prerequisites](#prerequisites)
- [AWS setup (once)](#aws-setup-once)
- [First deployment](#first-deployment)
- [Everyday commands](#everyday-commands)
- [Validation without AWS](#validation-without-aws)
- [Cost](#cost)
- [Safety model](#safety-model)
- [Troubleshooting](#troubleshooting)

## Architecture

```
                  your laptop                                         your sandbox account, us-east-1
 ┌───────────────────────────────────────┐         ┌──────────────────────────────────────────────────────────────┐
 │ make up-dev  (= deploy-dev, then      │         │  VPC 10.40.0.0/16 (dev) / 10.41.0.0/16 (staging)             │
 │      app-deploy-dev)                  │
 │  1 preflight: profile, account, region│  AWS    │   └ public subnet ── internet gateway   (no NAT Gateway)     │
 │  2 fmt + validate                     │  CLI    │       └ EC2 t4g (Ubuntu 24.04, Docker Compose)               │
 │  3 plan -out                          │ profile │           SG: 80/443 in only · no SSH · SSM Session Manager  │
 │  4 guard + checkov on the plan        │ ──────► │           IMDSv2, hop limit 1 · encrypted root (OS)          │
 │  5 review summary + cost estimate     │         │           data volume (gp3, KMS) at /var/lib/docker          │
 │  6 YOU type "dev <plan hash>"         │         │           Elastic IP ── <ip>.sslip.io                        │
 │  7 apply exactly that plan            │         │           role: reads /bos-<env>/* only                      │
 │  8 smoke: SSM Online                  │         │  SSM Parameter Store /bos-<env>/*  (secrets write-only)      │
 │  9 sanitised evidence/deployments/    │         │  KMS key · DLM snapshots · CloudWatch alarms → SNS → email   │
 └───────────────────────────────────────┘         │  AWS Budget · office-hours scheduler (dev)                   │
                                                   │  SSM document <env>-app: preflight / status / deploy BOS     │
                                                   │  ECR <env>/{memory,brain,salesops,mission-control}:<release> │
                                                   │  CodeBuild <env>-images (arm64, started by make only)        │
   state: S3 bucket (versioned, KMS, TLS-only,     └──────────────────────────────────────────────────────────────┘
   public access blocked, lock file, prevent_destroy)
```

| | dev | staging |
|---|---|---|
| Purpose | like today's BOS dev server | production-shaped rehearsal |
| Host | t4g.medium (4 GB) + 2 GB swap (D66) | t4g.medium (4 GB) |
| `BOS_ENV` | `dev` | `dev`: demo rep only, own prefix and hostname (D65) |
| Images | ECR, built by CodeBuild, pulled by the host | same (D63, D64) |
| Data volume | 30 GB, no final snapshot | 40 GB, final snapshot on teardown |
| Snapshots | daily, keep 7 | daily keep 7 + every 4 h keep 12 |
| Always on? | office hours (09:00–21:00 IST Mon–Fri) | yes, so tear it down when unused |
| Auto-recover | off | on |
| Alarm email | optional | required |
| Budget | $40 | $60 |

Why each piece exists, mapped to what today's hand-built BOS hosting does: `.claude/skills/bos-deploy/reference/bos-context.md`.
Diagram and data flow in more detail: [evidence/architecture.md](evidence/architecture.md).

## Layout

```
bootstrap/          one-time: state bucket (+ optional GitHub OIDC roles); local state
modules/            13 modules: network security compute storage artifacts secrets kms backup monitoring
                    scheduler app-deploy ops-access | state-backend github-oidc (bootstrap only)
envs/<name>/        dev, staging, preview: module calls only; values differ, code doesn't.
                    A new environment is a new folder with a terraform.tfvars (scripts and make find it)
policies/           checkov custom checks (CKV_BOS_1-4, 6), guard.py (CKV_BOS_5), negative tests
scripts/            preflight, deploy, app, bootstrap, instance, offline-plan, check, plan_summary, cost_estimate, sanitize
compose/            sandbox Compose overlay (keeps the Gmail reader and worker off)
.claude/            skill pack (skills/bos-deploy) and deny rules (settings.json)
.github/workflows/  ci.yml (no credentials), deploy.yml (OIDC + environment approval; off until a private repo)
evidence/           architecture, plans, policy results, checks, deployments, CI notes
```

## Prerequisites

| Tool | Version used | Check |
|---|---|---|
| Terraform | 1.15.8 (≥ 1.11 required for write-only secrets) | `terraform version` |
| AWS CLI | v2 (2.23) | `aws --version` |
| Python | 3.12 | `python --version` (Windows: `python`, not `python3`) |
| checkov | 3.4.14 | `pip install checkov==3.4.14` |
| bash + make | Git Bash; GNU Make 4.4.1 | Windows: `winget install --id ezwinports.make --scope user`, then open a new terminal. Without make, every target is `bash scripts/...` (`make -n <target>` prints it) |

## AWS setup (once)

### How authentication works

Terraform's AWS provider uses the same credential chain as the AWS CLI. You choose a **profile** with
`AWS_PROFILE=devops-sandbox` in `.env`. The CLI keeps the credentials in its own files (`~/.aws`), and Terraform and
the scripts use them from there. No key ever appears in this repository, in `.env` or in a chat.

### Option A (recommended): IAM Identity Center (SSO)

Credentials are short-lived (hours) and renewed with one login.

1. In your sandbox account's console, enable **AWS Organizations**. It's free; your account becomes the management
   account. IAM Identity Center needs an organization to give CLI access to an account.
2. Enable **IAM Identity Center** in us-east-1. Create a user for yourself and a permission set: AdministratorAccess
   is practical for a personal sandbox (see [minimum permissions](#minimum-permissions)). Assign the user and the
   permission set to your account.
3. Configure the CLI profile:
   ```bash
   aws configure sso --profile devops-sandbox
   #   SSO session name: devops-sandbox
   #   SSO start URL:    the "AWS access portal URL" from Identity Center
   #   SSO region:       us-east-1
   #   then pick your account and permission set; default region us-east-1; output json
   aws sso login --profile devops-sandbox     # each day, or when the session expires
   ```

### Option B: IAM user with access keys (simpler, long-lived)

Create an IAM user with MFA and an access key, then run `aws configure --profile devops-sandbox` (region us-east-1).
The key stays in `~/.aws/credentials`. Rotate it, and never paste it anywhere.

### Point the project at your sandbox

```bash
cp .env.example .env          # then edit .env:
#   AWS_PROFILE=devops-sandbox
#   SANDBOX_ACCOUNT_ID=<your 12-digit account ID>      (aws sts get-caller-identity --profile devops-sandbox)
#   AWS_REGION=us-east-1
#   TF_VAR_alarm_emails='["you@yourdomain"]'    (single quotes: .env is read by bash)
make whoami                   # preflight: prints the masked account and region, or says what's wrong
```

`make whoami` runs `scripts/preflight.sh`. It stops when:
- `AWS_PROFILE` is missing or set to `bos`
- the live identity's account isn't `SANDBOX_ACCOUNT_ID`
- the account is a known BOS production account
- the CLI region differs from the environment's region

Every script that touches AWS runs it first. Terraform checks the account again with `allowed_account_ids`.

### Minimum permissions

For a personal sandbox, use **AdministratorAccess** on the SSO permission set. If you want a scoped role, the
narrowest definition this pipeline is known to need is the per-environment apply role in `modules/github-oidc`. It
covers:
- EC2/VPC actions pinned to the region
- IAM roles, policies and instance profiles named `bos-<env>-*`, which may only be created with the permissions
  boundary
- SSM parameters under `/bos-<env>`, plus SSM documents
- KMS, CloudWatch and Logs, SNS, Budgets, DLM, EventBridge Scheduler
- S3 on the state bucket, under its own `envs/<env>/` key

To run the bootstrap itself (creating the bucket, the OIDC provider and the IAM roles), you need administrator rights.

### GitHub OIDC (later, optional)

`.github/workflows/deploy.yml` deploys from GitHub Actions with no stored keys: a read-only plan role, and one apply
role per environment behind a GitHub environment whose required reviewer is the approval. **Set this up only for a
private repository**, because a public one would publish internal BOS material. Steps:
1. Set `TF_VAR_github_repository=owner/repo` in `.env`.
2. Run `make bootstrap-plan` and `make bootstrap-apply`.
3. Add the outputs as repository secrets (`AWS_ACCOUNT_ID`, `AWS_PLAN_ROLE_ARN`, `ALARM_EMAILS`,
   `PERMISSIONS_BOUNDARY_ARN`, `GITHUB_OIDC_PROVIDER_ARN`).
4. Create the environments `bos-dev` and `bos-staging`, each with a required reviewer and an `AWS_APPLY_ROLE_ARN`
   secret.

## First deployment

```bash
make whoami                       # 1. the right account and region?
make bootstrap-plan               # 2. read the plan: the state bucket and its KMS key
make bootstrap-apply              #    type "bootstrap" to approve
make bootstrap-output             #    -> state_bucket
cp envs/dev/backend.hcl.example envs/dev/backend.hcl   # 3. put the bucket name in (gitignored)
make plan-dev                     # 4. plan, gates, review and cost estimate; changes nothing
make up-dev                       # 5. ONE command: infrastructure, then BOS (two typed approvals, below)
```

`make up-<env>` is `make deploy-<env>` followed by `make app-deploy-<env>`, with nothing to do in between:
1. plan, gates, review and cost estimate → you type `dev <8 characters of the plan hash>` → apply exactly that plan
2. package the BOS release → you type `dev deploy <last 8 of the release id>` → upload → CodeBuild builds the images
   into ECR → the deploy waits for the new host to come online → the host pulls and starts BOS → HTTPS check

There are two approvals because they approve two different things: an infrastructure plan, and a release of internal
BOS source leaving your laptop. Each is typed against its own hash, so neither can be approved by accident. The same
commands work for `staging` (and any other folder in `envs/`): everything environment-specific is in `envs/<env>/`.

To tear down: `make down-dev` (the same as `make destroy-dev`). It runs a destroy plan through the same gates and asks for the same approval. The
state bucket stays (`prevent_destroy`).

## Deploying the BOS application

The infrastructure is half the job; `make app-deploy-<env>` (the second half of `make up-<env>`) puts BOS itself on
the host. BOS publishes no images: Compose builds them from four source trees. Here they're built once per release on
CodeBuild and kept in the environment's private ECR repositories (D63, D64). The bootcamp ships those as read-only snapshots of the v1.5
production release of 9 Nov 2026 (`VERSIONS.txt`, three folders above this project):

| Service (Compose) | Image | Built from |
|---|---|---|
| postgres | `pgvector/pgvector:pg16` | public |
| memory-migrate, memory | `bos-v15-memory:v1.5` | `bos-memory-v1.5` (main 4160b94) |
| brain, fake-model | `bos-v15-brain:v1.5` | `bos-brain-v1.5/engines` (v15-upgrade 4a22114) |
| salesops-api (worker and reader stay **off**) | `bos-v15-salesops:v1.5` | `BOS-SalesOps/src` (v1.5 89f0309) |
| mission-control (Caddy, HTTPS) | `bos-v15-mission-control:v1.5` | `docker/mission-control` + `BOS-SalesOps/mission_control` |
| logs, log-socket (server overlay) | `amir20/dozzle`, `tecnativa/docker-socket-proxy` | public |

```bash
make release            # optional: package the snapshots locally and see the manifest (no AWS)
make app-deploy-dev     # package -> YOU type "dev deploy <8 chars>" -> upload -> CodeBuild -> ECR -> host pulls, starts
make app-status-dev     # which release runs, and every service's state (read-only)
make app-deploy-dev RELEASE=r-20261204-694d3f70   # roll back / redeploy: images already in ECR, nothing rebuilt
```

How it works (D58):
1. `scripts/release.py` packs the four snapshots into checksummed tarballs: a release `r-<date>-<hash>`.
2. After your approval, they're uploaded to the environment's private, encrypted artifacts bucket.
3. CodeBuild (arm64, the host's architecture) checks the checksums and runs **BOS's own** `docker compose build`, with
   the build values a sandbox host uses (analytics off). It pushes the four images to ECR tagged with the release id:
   tags are immutable and scanned on push, and the newest 5 per image are kept. Images already there are not rebuilt.
4. Over SSM, the host:
   - checks the checksums and unpacks the snapshots to `/opt/salesops-v15/<repo>` (BOS's scripts and compose files)
   - runs **BOS's own** steps: `reps.py merge`, `env-from-ssm.py`
   - pulls the release's images from ECR, tags them with the names BOS's compose file runs, and
     `docker compose up --no-build --wait`; then `seed.sh` and `preflight.sh`
   - finally checks Mission Control over HTTPS. If anything fails, it prints the release to roll back to.
5. Evidence: `evidence/deployments/<time>-<env>-app-deploy/` holds the approval, the manifest, the build result and
   each image's digest and scan status (no account ID).

Allow 15 to 25 minutes for the first build of a release. A redeploy or rollback of a release already in ECR skips it.

**Sandbox safety, enforced rather than promised (D59):**
- The sandbox Compose overlay is added to `COMPOSE_FILE`, so the Gmail reader and the worker stay off. The deploy stops
  if either runs anyway.
- Dev serves only the demo rep (BOS does that itself for `BOS_ENV=dev`).
- The model is `fake`, Google sign-in stays `unset`, and the send allowlist is empty.
- Seed data is the synthetic Stellar Technologies set.

Dev and staging both run BOS in `BOS_ENV=dev` mode (D65). BOS's prod mode serves every real rep and switches on
HubSpot and research features that need production credentials, so it has no place in the sandbox. Preview still runs
`BOS_ENV=prod`, so its application deploy stops safely (D61). Irona isn't deployed (D61).

## Everyday commands

| Command | Needs AWS | What it does |
|---|---|---|
| `make validate` | no | everything below "no", plus validate, terraform test and offline plans |
| `make validate-quick` | no | fmt, guard, static checkov, policy self-test |
| `make policy-check` | no | negative tests: insecure changes must fail |
| `make offline-plan-dev` | no | a real plan with fake credentials, written to `evidence/plans/dev/` |
| `make cost-dev` | no | cost estimate of that plan |
| `make whoami` | yes, read-only | preflight |
| `make up-dev` / `make down-dev` | yes, **you approve** | the whole environment and BOS in one command / tear it down |
| `make plan-dev` | yes, read-only | plan, gates, review and cost estimate |
| `make deploy-dev` / `make destroy-dev` | yes, **you approve** | plan, gates, approval, apply, evidence |
| `make app-preflight-dev` | yes, read-only | host readiness over SSM |
| `make app-status-dev` | yes, read-only | which BOS release runs and the services' state |
| `make app-deploy-dev` | yes, **you approve** | package, upload, build images (CodeBuild → ECR), host pulls and starts BOS |
| `make release` | no | package the BOS source snapshots locally (`.release/<id>/`) |
| `make stop-dev` / `make start-dev` | yes | stop the host between sessions |
| `make output-dev` | yes, read-only | hostname, instance ID, SSM session command |

Replace `dev` with `staging` for the other environment.

## Validation without AWS

An evaluator needs no AWS account:

```bash
make validate          # or: bash scripts/check.sh
```

It runs these steps, each writing to `evidence/checks/`:
1. `terraform fmt -check`
2. `guard.py` (production identifiers, credentials, account IDs)
3. static checkov
4. the policy negative tests
5. `terraform validate` of all three roots
6. `terraform test` of six modules, against a mocked AWS
7. offline plans of dev and staging: real roots, fake credentials, local backend, with checkov, guard and the cost
   estimate on the plan

## Cost

Estimates at us-east-1 on-demand prices, as of 3 Dec 2026. Every `make plan-<env>` prints the figure for the actual
plan (`scripts/cost_estimate.py`).

| | dev | staging |
|---|---|---|
| Always on | about $22/month | about $36/month |
| With office hours | about $13/month | n/a (always on) |
| Per day while it exists | about $0.75 | about $1.20 |

Plus small usage-based items: flow logs, snapshots, data transfer.

The biggest costs are the instance, the public IPv4 address ($3.65/month, charged even while the instance is stopped),
and the disks. These choices keep it cheap:
- no NAT Gateway (it would cost about $33/month): the host sits in a public subnet behind a security group that
  allows only 80 and 443, and reaches SSM over the internet gateway
- no load balancer
- Graviton instances
- the gp3 baseline (no paid IOPS)

**Stopping spend:**
- `make stop-dev` stops the instance; the disks and IP still cost money.
- `make destroy-dev` stops everything except the state bucket (cents) and snapshots.
- Staging leaves a final snapshot by design. Delete leftover snapshots in the EC2 console (Snapshots, filtered by tag
  `Environment`).
- A deleted KMS key waits 7 days before it's gone.
- The budget emails you at 80% of actual and 100% of forecast spend.

## Safety model

| Risk | Control |
|---|---|
| Wrong AWS account (including BOS production) | `preflight.sh` (profile, `SANDBOX_ACCOUNT_ID`, live identity, known BOS accounts) + Terraform `allowed_account_ids` |
| Applying something nobody reviewed | apply runs only the saved plan file whose SHA-256 you typed; CI: environment reviewer + hash check |
| Insecure change | checkov static + plan gates, CKV_BOS_1-6; negative tests prove they fail |
| AI agent applying or destroying | `.claude/settings.json` denies apply/destroy/state, deploy/destroy targets, AWS create/delete/put, `send-command`, reading `.env`/state/credentials |
| Secrets in git or state | write-only SSM parameters; `.gitignore`; guard fails hard-coded keys and account IDs |
| Secrets or account details in evidence | `scripts/sanitize.py` masks account IDs, public IPs, emails, key IDs, session names |
| Losing state | S3 versioning; bucket and key `prevent_destroy` |
| Losing data | data volume separate from the host; DLM snapshots; staging final snapshot |
| Real mail or staff addresses | sandbox Compose overlay keeps the reader and worker off, empty send allowlist; `BRAIN_MODEL = fake` |

## Troubleshooting

| Symptom | Fix |
|---|---|
| `preflight: no working credentials` | SSO: `aws sso login --profile devops-sandbox`. IAM user: `aws configure list --profile devops-sandbox` |
| `credentials belong to account ****1234, not your sandbox` | wrong profile or `SANDBOX_ACCOUNT_ID`; fix `.env`. Never "fix" it by changing the check |
| `the CLI region is eu-west-1 but dev is in us-east-1` | set `AWS_REGION=us-east-1` in `.env` |
| `no envs/dev/backend.hcl` | copy `backend.hcl.example`, put in the bucket from `make bootstrap-output` |
| `AWS account ID not allowed` from Terraform | `allowed_account_ids` caught a wrong account: same fix as above |
| `the plan file changed after it was reviewed` | someone re-planned; run `make plan-dev` again and re-read |
| `Error acquiring the state lock` | another run is in progress; wait. Never force-unlock while it runs |
| `make app-preflight-dev` says first boot not finished | wait about 5 minutes; check `/var/log/bos-bootstrap.log` over `aws ssm start-session` |
| SSM never shows Online | the instance needs outbound 443 (the security group allows all egress) and its role; check `make output-dev` → `ssm_session_command` |
| `terraform init` takes minutes on Windows | expected the first time (700 MB provider); the scripts reuse `~/.cache/bos-infra` |
| `python3` opens the Microsoft Store | use `python`; the scripts detect this |

More: [DECISIONS.md](DECISIONS.md) · [WRITEUP.md](WRITEUP.md) · [LEARNINGS.md](LEARNINGS.md) · [policies/README.md](policies/README.md) · [evidence/](evidence/README.md)
