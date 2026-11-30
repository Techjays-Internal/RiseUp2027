# My review of the agent-generated staging environment

**Input:** the 4-line prompt in `staging-prompt.md`, given to a fresh Claude agent with no conversation history.
Everything else it knew came from `.claude/skills/bos-infra/` and the repo.

**Output:** `infra/envs/staging/` (7 files) and an offline plan in `evidence/week1/plans/staging/`. The agent's own
report is in `agent-report.md`.

## What it got right

- **Composed, didn't invent.** The root has no `resource` blocks and doesn't touch `infra/modules/`. File layout,
  variables and outputs match dev, so `offline-plan.sh` and the pipeline work unchanged.
- **Wrote the environment spec first**, as the pack asks: a comment block at the top of `main.tf` listing each value
  that differs from dev and why ("t4g.medium (4 GB): 'give v1.5 at least 4 GB'", "bos_env prod: deploys the
  production branches; BOS_ENV accepts only dev|prod").
- **Values match the pack's environment table** and the BOS docs: t4g.medium, no swap, 50 GB, 4-hourly snapshots
  keeping 12, auto-recover, $60 budget, CIDR `10.41.0.0/16` (no overlap with dev), 30-day flow logs, fake model,
  sandbox overlay, termination protection off.
- **Left the scheduler out**, and said why in the file ("production-shaped means always on. Tear staging down when it
  is not in use").
- **Gates:** offline plan **51 to create, 0 to update/replace/delete**; checkov plan gate 165 passed, 0 failed,
  2 skipped (the module's inline skips); guard passed.

`diff -r infra/envs/dev infra/envs/staging` shows values only. That diff was the point of D7: differences between
environments show up in the root, not hidden in a wrapper.

## What I corrected

| # | Finding | Why it matters | What I did |
|---|---|---|---|
| 1 | `alarm_emails` kept dev's `default = []` | A production-shaped environment whose status alarms, auto-recover notices and budget warnings go to nobody isn't production-shaped. The plan would pass every gate. | Removed the default in `infra/envs/staging/variables.tf` and added a validation: at least one address. **This gap was in my skill pack and dev template, not only in the agent's output.** The pack's table now says staging requires an alarm email. |

## What the agent found that I had missed

The agent's report (`agent-report.md`, point 1) flagged a real risk, and I verified it in the code.
`deploy/aws/env-from-ssm.py` merges `server.env` over `PROD_SERVER` (`/salesops-v15`, the prod hostname), and its
"never prod's prefix" check runs only when `BOS_ENV=dev`. So a staging host (`BOS_ENV=prod`) that lost its
`server.env` would quietly aim at production's prefix.

Why it can't reach production from our environments: the host role may read only `/bos-staging/*` (CKV_BOS_3, the
`secrets` module's read policy), and the sandbox account has no `/salesops-v15` parameters. The deploy would fail with
AccessDenied. The proper fix is BOS application code: apply the same check to any host whose hostname isn't prod's.
Logged as D28 and proposed for the BOS team, not made.

## What I considered and left alone

| Finding | Decision |
|---|---|
| `detailed_monitoring = true` and `frequent_retain_count = 12` restate module defaults | Kept: explicit is better in a production-shaped root, and a module default change won't silently alter staging |
| `ingress_cidrs` stays `0.0.0.0/0` | Kept: Caddy needs port 80 open to the internet for Let's Encrypt's HTTP-01 challenge. 443 could be narrowed to office IPs later, but that's a product decision, not an infra one |
| KMS deletion window 7 days | Kept for the sandbox, as the pack says. Production should use the module default (30) |
| `bos_env = "prod"` on a staging host | Correct, and logged as D16: the BOS deploy script accepts only dev or prod |

## Do the same modules fit both environments?

Yes. No module change was needed for staging. The one misfit is naming (staging must say `BOS_ENV=prod`), and that
belongs to BOS's deploy script, not to the modules (D16).
