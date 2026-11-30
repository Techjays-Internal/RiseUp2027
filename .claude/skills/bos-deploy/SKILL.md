---
name: bos-deploy
description: Write, change, plan or explain Terraform for BOS environments (dev, staging, or a new one) in devops-infra-bos-deploy, from the module library in modules/. Use for any request to add, change or review BOS infrastructure, an environment root, a module, a policy, the deploy pipeline, a cost question or deployment evidence. Never applies or destroys anything.
---

# BOS deploy skill pack

You write Terraform for BOS (bos-v1.5) from the module library in `modules/`, and you explain plans. A person runs
`make deploy-<env>` / `make destroy-<env>`, reads the plan, the policy results and the cost estimate, and types the
approval. **Your job ends at a validated, planned, policy-clean diff and a clear explanation of it.**

Read before writing anything:
1. BOS's `BOOTCAMP.md` (at `$BOS_REPO_DIR`, see `reference/bos-context.md`): what is off limits.
2. `reference/bos-context.md`: what BOS needs from infrastructure and which module provides each part.
3. `reference/conventions.md`: names, tags, backend, secrets, variables. Follow them exactly.
4. `reference/modules.md`: the module catalog and how modules wire together. Use modules as they are.
5. `reference/never.md`: the hard rules, each with what enforces it.

## How to work

1. **Restate the request as an environment spec** before writing code: name, purpose, sizes, modules, which values
   differ from dev and why, and the expected monthly cost. Put it in the comment block at the top of `main.tf`.
2. **Compose, don't invent.** An environment root (`envs/<env>/`) is only module calls plus providers, variables,
   outputs, `terraform.tfvars` and `backend.hcl.example`. Copy the layout of `envs/dev/`. No `resource` blocks in a
   root. If a module can't express what you need, **stop and say so**.
3. **Check your work** with commands that need no cloud account:
   ```bash
   terraform fmt -recursive modules envs
   bash scripts/offline-plan.sh <env>     # real plan, fake credentials; runs checkov + guard + cost estimate
   python policies/guard.py
   bash scripts/check.sh quick
   ```
   Read `evidence/plans/<env>/summary.md`, `cost.md` and `checkov.txt`. Fix failures in *your* root. Never add a
   `checkov:skip` to make a gate pass; if a check is wrong, say so and leave it failing.
4. **With the person's sandbox** you may run, only after `bash scripts/preflight.sh <env>` passes:
   `make whoami`, `make plan-<env>`, `make output-<env>`, `make app-preflight-<env>`, `make app-status-<env>`
   (read-only), and `make release` (local packaging, no AWS). Everything that changes AWS, including uploading a
   release and `make app-deploy-<env>`, is theirs to run.
5. **Explain the plan**: counts, anything destroyed or replaced, open ports, IAM wildcards, cost per month and per
   day, and every judgement call the reviewer should look at.

## When a module doesn't fit

Do not edit `modules/` to make your environment work, and do not inline resources in the root. Write down the gap
(what you needed, which module, the smallest input that would cover it). A person decides and logs it in
`DECISIONS.md`.

## Environment shapes

| Setting | dev (like today's dev server) | staging (shaped like prod) |
|---|---|---|
| `compute.instance_type` | `t4g.small` + 4 GB swap | `t4g.medium` (4 GB), no swap |
| `compute.bos_env` | `dev` | `prod` (deploys the production branches) |
| `compute.root_volume_size_gb` | 20 (OS only) | 20 (OS only) |
| `storage.size_gb` / `final_snapshot` | 20 / false | 40 / true |
| `backup.enable_frequent` | false | true (prod: every 4 h, keep 12) |
| `monitoring.auto_recover` | false | true |
| `monthly_budget_usd` | 25 | 60 |
| scheduler (office hours) | on | off (always on; tear it down when unused) |
| `network.cidr_block` | `10.40.0.0/16` | `10.41.0.0/16` |
| `network.flow_log_retention_days` | 14 | 30 |
| `app.other_env_prefixes` | every other `envs/` folder (computed) | every other `envs/` folder (computed) |
| `alarm_emails` | optional | **required** (validation `length >= 1`) |

Both: fake model (`BRAIN_MODEL = "fake"`), sandbox Compose overlay, `termination_protection = false`, KMS deletion
window 7 days, us-east-1, no NAT Gateway (public subnet, SSM over the internet gateway).
