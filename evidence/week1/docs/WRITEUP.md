# Rise Up — Saturday Write-up: Week 1

**Name:** Al Amran · **Team:** DevOps · **Track:** DevOps (RiseUp 2027) · **Week:** 1 ·
**Topic / blip:** Context-aware infrastructure delivery: single-click BOS environments from one module library, plus
an agent skill pack

## What I tried

I turned BOS's hand-built AWS hosting (one EC2 host per environment, secrets in Parameter Store, SSM-only access,
snapshots, alarms, all set up by hand) into a **Terraform module library** and **two environments**: dev, like today's
dev server, and staging, shaped like production. Each comes up and tears down from one entry point that forces a
human plan review and approval. Then I wrote an **agent skill pack** and had an agent generate the staging environment
from a 4-line prompt.

## What worked (and how I checked it)

- **10 small modules, 2 environments, same modules, only the values differ.** `network`, `kms`, `secrets`, `host`,
  `backup`, `monitoring`, `scheduler` and `ops-access` per environment; `state-backend` and `github-oidc` for
  bootstrap. Dev plans 55 resources, staging 51 (no office-hours scheduler).
  *Check:* an offline `terraform plan` of each real root, with no cloud account (`evidence/week1/plans/`), and
  `terraform test` with mocked AWS: 8 of 8 pass (`evidence/week1/checks/06-test-*.txt`).
- **It keeps what today's hosting does.** SSM-only host (no SSH, only 80/443), Elastic IP and sslip.io hostname,
  `server.env` with `BOS_ENV`/`BOS_SSM_PREFIX`/`SERVER_HOSTNAME`, a role that reads only its own prefix, DLM
  snapshots matching prod's schedule, status alarms, budget, office hours, a GitHub OIDC deploy role.
  *Check:* the mapping table in `.claude/skills/bos-infra/reference/bos-context.md`, and the plan excerpts in
  `evidence/week1/plan-review.md`.
- **No secret value ever enters Terraform state or a plan.** All 14 parameters `env-from-ssm.py` requires are created;
  generated ones use write-only arguments. *Check:* the plan shows `value_wo = (write-only attribute)`; a test asserts
  every required parameter exists.
- **Policy gates I own.** checkov's built-in checks plus 5 BOS rules, each traced to a line in the BOS docs: tags,
  80/443-only ingress, SSM reads scoped to one prefix, every host snapshotted, no production identifiers.
  *Check:* static gate 354 passed / 0 failed; plan gate dev 185/0, staging 165/0. **Evidence of a policy catching a
  bad change:** `infra/policies/tests/run.sh` feeds in SSH from anywhere, exposed Postgres, `GetParameter*` on `*`, an
  untagged scratch host and reused production IDs. Every one is caught by the right rule.
- **Single-click with a human in it.** `make up ENV=dev` runs plan → guard + checkov on the plan → review summary
  (destroys, replacements, open ports, wildcards, missing tags) → I type `dev <first 8 of the plan's SHA-256>` →
  `terraform apply <that plan file>`. `make down` does the same with a destroy plan. In CI, a GitHub environment's
  required reviewer is the gate, and the apply job checks the plan file's hash.
- **The agent followed the pack.** It generated `infra/envs/staging` from a 4-line prompt with no other context. The
  root contains only module calls, an environment spec explaining each difference from dev, and both gates pass.
  I made one correction: staging alarms could notify nobody, so I now require an alarm email. The agent also found
  a risk I'd missed: `env-from-ssm.py` falls back to production's SSM prefix if a prod-mode host loses its
  `server.env`. Our per-environment IAM scoping turns that into an AccessDenied instead of a leak, and the fix is
  proposed to the BOS team (D28). *Check:* `evidence/week1/agent/`.

## What I'd reuse

- **The module library** (`infra/modules/`): any single-host Docker Compose service on AWS can use `network` + `kms`
  + `secrets` + `host` + `backup` + `monitoring` as they are.
- **The skill pack pattern** (`.claude/skills/bos-infra/`): context (what the app needs and why), conventions, a
  module catalog, and a "never" list where **every rule names what enforces it**. Here that's `.claude/settings.json`
  deny rules for `terraform apply/destroy/state`, checkov, the guard, and `allowed_account_ids`.
- **`offline-plan.sh`**: a real plan of the real root with fake credentials, so CI and reviewers without cloud
  access can see what will be built and run policy on it.
- **The plan-approval pattern**: approve a *hash*, not "yes"; apply the saved plan file only.
- **The bad-change self-test**: a policy you can't show failing isn't a policy.

## What I'd warn others about

- **Read the app's code, not just its docs.** `env-from-ssm.py` hard-codes `us-east-1` and `COMPOSE_FILE`, and the
  server Compose overlay turns the real Gmail reader on. None of that is in the hosting docs, and each would have
  broken or endangered a sandbox.
- **checkov on a plan JSON reports false failures** for anything referencing a resource created in the same plan
  (the KMS key ARN is "known after apply", so it reads as null). Compare with the static scan before believing them.
- **Your own guard can break silently.** A shell-escaping slip turned a regex `\b` into a backspace character and
  quietly disabled the "no production SSM prefix" rule. Only the policy self-test noticed. Test your tests.
- **Terraform mocks don't support ephemeral resources yet,** and mocked data sources invent random strings (a random
  "partition" fails ARN validation). Mock those explicitly.
- **Windows:** `python3` can be the Microsoft Store stub, and `terraform init` copies the ~700 MB AWS provider per
  directory (minutes each). Use a persistent `TF_DATA_DIR`.
- **A "current AMI" lookup without `ignore_changes` will one day plan a replacement of your database host.**

## Where is the documentation / repo

- Repository: the bootcamp repo, branch frozen by `bootcamp-submit` → *add the link after submitting*
- Start at `README.md` (what it does, prerequisites, create/teardown, checks, credentials). Then `DECISIONS.md` (29
  decisions), `LEARNINGS.md` (repos studied), `evidence/week1/` (all outputs), `infra/policies/README.md`.

## What I'll demo (5 minutes)

1. **The problem (30 s):** a hand-built dev server and prod host, mapped to 10 modules (README diagram).
2. **The policy catching a bad change (1 min):** `bash infra/policies/tests/run.sh`: SSH, Postgres, wildcard SSM
   read, untagged host, prod IDs, all caught.
3. **The agent and the skill pack (1.5 min):** the 4-line prompt → `diff -r infra/envs/dev infra/envs/staging`,
   values only, each one justified. Then my correction (alarms to nobody), and the deny rules that stop it from
   applying.
4. **Single-click with approval (1 min):** `make offline-plan ENV=staging` → `summary.md`; show the
   `bos-env.sh` approval prompt (type the plan hash) and the `infra-deploy.yml` approval gate.
5. **One thing the AI got wrong (1 min):** the backspace character that disabled the guard, caught only by the
   self-test.

Honest limits: nothing was applied to AWS this week, so every plan is offline (no refresh, fake AMI ID, IAM not
validated by AWS). The BOS application isn't deployed onto the host (the service repos aren't in the zip). The
`COMPOSE_FILE` gap needs a 3-line change in BOS code, proposed but not made.
