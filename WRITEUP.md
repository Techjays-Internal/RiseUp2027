# Rise Up — Write-up: devops-infra-bos-deploy

**Name:** Al Amran · **Team:** DevOps · **Track:** DevOps (RiseUp 2027) ·
**Topic:** Context-aware infrastructure delivery: human-approved, single-command BOS environments in a personal AWS
sandbox

## What I tried

I took my Week 1 module library and turned it into a separate project that deploys for real into my own AWS sandbox,
not just plans offline. It has:
- **Two environments from the same modules.** Dev is cheap, with office hours. Staging is production-shaped: always
  on, 4-hourly snapshots and required alarms.
- **One command to bring an environment up, and one to tear it down:** `make up-<env>` and `make down-<env>`.
  - `up` first applies the infrastructure.
  - It then builds BOS's images on CodeBuild into the environment's own ECR repositories.
  - The host pulls the images and starts BOS with BOS's own scripts.
- **A preflight** that proves the credentials are the sandbox before anything touches AWS.
- **The plan, policy results and cost estimate** in front of me before I type an approval, every time.
- **Sanitised evidence** of every run.
- **An AI skill pack** that writes and explains the Terraform but is denied every command that changes AWS.

I compared two architectures before building the release path (D63): EC2 + Docker Compose + ECR, and ECS (on EC2 or
Fargate). I chose Compose + ECR:
- It runs BOS's own compose files and scripts unchanged.
- It costs about $36/month, against roughly $90–100 for Fargate.
- TechJays' Memory service made the same move, from Fargate to EC2 + ECR.

## What worked (and how I checked it)

- **Both environments came up for real and served BOS.**
  - Staging: `make up-staging` created **75 resources**, built the four images on CodeBuild (`build SUCCEEDED`) and
    pushed them to ECR. The host pulled them, and BOS's own preflight passed **10 of 10**: containers, databases,
    memory recall, seed, and the Mission Control page.
  - Mission Control answered **HTTP 200 over HTTPS with a trusted certificate**.
  - Evidence: `evidence/deployments/20261204T171505Z-staging-create/`, `…171858Z-staging-app-deploy/`.
  - Dev: created 78 resources, and BOS ran with 8 healthy services. I checked those by hand with `make app-status-dev`
    and from my laptop.
  - Both were torn down through the same plan, gates and typed approval: dev's 78 resources destroyed, and nothing
    left tagged for it.
- **Same modules, only values differ.** There are 16 modules; this week added `security`, `storage`, `artifacts`,
  `app-deploy`, `registry` and `image-build`.
  - *Check, all offline and with no AWS credentials (`make validate`, `evidence/checks/`):*
    - static checkov: **471 passed / 0 failed**
    - **30 `terraform test` runs in 8 modules**, with mocked AWS
    - `terraform validate` of all four roots
    - offline plans for dev, staging and preview (81 / 77 / 77 resources), both gates clean
- **The wrong account is refused before anything runs.** `preflight.sh` stops on:
  - no profile, or the `bos` profile
  - a malformed or BOS production account ID
  - a live identity in another account
  - a different region

  When I moved to a new sandbox account, a stale local state file showed up in the plan review, before it could create an
  unencrypted state bucket.
- **Policies, with negative tests.** checkov built-ins plus 6 BOS rules. `make policy-check` feeds in 12 insecure
  changes, among them:
  - SSH from anywhere and exposed Postgres
  - `GetParameter*` on `*`
  - untagged or unencrypted resources
  - a public RDS instance or S3 bucket
  - reused production IDs and hard-coded keys

  All 12 are caught by the right rule (`evidence/policy/`).
- **IAM scoping proven on the live hosts.** Each host read its own 14 parameters and got **AccessDenied** on every
  other environment's parameters.
- **Sandbox safety enforced, not promised:**
  - the Gmail reader and worker stay off, and the deploy stops if either runs
  - only the demo rep is served, with synthetic data
  - the model is fake
  - images are built with analytics off, and the host refuses images built differently
- **The cost is shown before approval:** dev $35.58/month always on ($18.43 with office hours); staging $36.38/month.
  There's no NAT Gateway, and no ALB or RDS.
- **The live runs found 7 bugs the offline checks couldn't.** All are fixed, logged and, where possible, covered by a
  test (D51–D53, D67–D69):
  - A guard false positive.
  - A paging bug.
  - Three policy checks that fire only once an environment exists.
  - `sudo -i` expanding `$1` to nothing.
  - A script fed to bash on stdin ending early with a false "Success". BOS was up, but the deploy had claimed checks
    it never ran.

## What I'd reuse

- **`make up-<env>` / `down-<env>`**: one command per environment, with two approvals typed against their own hashes:
  the infrastructure plan, and the release of internal source.
- **Content-addressed releases plus immutable ECR tags.** A release ID always means the same bytes, so a rollback is
  `make app-deploy-<env> RELEASE=<id>`: a pull, no rebuild.
- **On-demand CodeBuild instead of a pipeline**: no webhook or trigger, started only after an approval, and it skips
  images the registry already has.
- **`preflight.sh`**, **`cost_estimate.py`** (price the plan you're about to approve, locally) and **`sanitize.py`**
  (mask account IDs, public IPs and emails before output becomes evidence).
- **An application deploy as an SSM document with a read-only preflight**, not a Terraform provisioner.
- **From Week 1:** approve a plan's hash, not "yes"; apply only that plan file; a never-list where each rule names
  what enforces it.

## What I'd warn others about

- **New AWS accounts on the free plan only launch free-tier instance types.** t4g.medium failed with "not eligible for
  Free Tier" after 69 resources had already been created. Use a paid-plan sandbox if BOS needs 4 GB.
- **SSM Run Command:**
  - It uses `/bin/sh` (dash).
  - `sudo -i` expands `$` variables in the command it's given.
  - A script fed to bash on stdin can be swallowed by any command that reads stdin. Write the script to a file and run
    it with `</dev/null`.
- **`.env` is read by bash:** a JSON list needs single quotes around it (`'["you@domain"]'`), or the double quotes are
  stripped.
- **A public IPv4 address costs about $3.65/month even while the instance is stopped.** Only teardown is free.
- **IAM Identity Center needs AWS Organizations** before it can give CLI access to an account.
- **A "no hard-coded account IDs" regex also matches provider lock-file hashes.** Test new guard rules against the
  whole repo first.

## Where is the documentation / repo

- The project folder `devops-infra-bos-deploy/` is the one infrastructure project for BOS (Week 1's `infra/` was
  consolidated into it, D57).
- Start at `README.md`: architecture, AWS setup, `make up/down`, the BOS application deploy, validation, cost and
  troubleshooting.
- Then read:
  - `DECISIONS.md`: D30–D69, dated, with reasons. D1–D29 carry over from Week 1
    (`evidence/week1/docs/DECISIONS.md`).
  - `LEARNINGS.md`, plus Week 1's log in `evidence/week1/docs/LEARNINGS.md` (Langfuse, terraform-aws-modules, how
    BOS is hosted today)
  - `evidence/week1/`: the agent-generated staging (prompt and result) and the plan review of what the AI got wrong
  - `policies/README.md`
  - `evidence/`: checks, plans, policy, deployments, releases

## What I'll demo (5 minutes)

1. **Preflight refusing the wrong account (30 s):** `make whoami`, then the same with a production account ID in
   `.env`.
2. **Policies catching insecure changes (1 min):** `make policy-check`.
3. **Plan against live staging (1.5 min):** `make plan-staging` shows the gates and the cost, and reports no changes:
   what runs matches the code.
4. **The full one-command run (1 min):** the evidence of `make up-staging`: both approvals, the CodeBuild result, the
   image digests, the 10-of-10 BOS preflight and HTTPS 200.
5. **Mission Control live (1 min)** in the browser, served from the staging host.

After the session, `make down-staging` tears staging down through the same plan and approval.

**Honest limits:**
- Dev's last full run predates the stdin fix (D69). Its services were checked by hand rather than by the deploy's own
  preflight. Staging ran the fixed path end to end.
- The image scan status shows as empty in the evidence.
- Irona isn't deployed. It has no images, needs real accounts and keys, and calls a BOS decision API that isn't in the
  v1.5 release (D61).
