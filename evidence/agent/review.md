# Fresh-agent run: my review (4 Dec 2026)

The agent had only the repository and a 4-line prompt ([prompt.md](prompt.md)). Its report is in
[agent-report.md](agent-report.md). I checked its work myself rather than trusting the report.

## What I verified independently

| Claim | How I checked | Result |
|---|---|---|
| Built from modules only | `grep -c '^resource' envs/preview/*.tf` | 0 resource blocks |
| No module, policy or agent-rule changes | file timestamps since the prompt was written | `modules/`, `policies/`, `.claude/` untouched |
| Plan: 54 to create | reran `scripts/offline-plan.sh preview` | 54 to create, 0 update, 0 replace, 0 delete |
| Policy gates clean | the same run | checkov 168 passed / 0 failed / 3 skipped (the documented plan-gate skips); guard passed |
| No skips added | `diff envs/staging envs/preview` | none |
| Cost $34.78/month | the same run | $34.78/month (staging $36.38) |
| Quick checks still pass | `scripts/check.sh quick` | all 4 ok |
| Daily snapshot at 21:30 UTC | `modules/backup/main.tf` | correct |
| AWS untouched | the prompt said so; deny rules block apply, destroy and AWS changes | no AWS command in its report or its changes |

## What it got right

- **It found the skill pack by itself.** It wasn't told which files to read. `AGENTS.md` led it to
  `.claude/skills/bos-deploy/`, and it followed the pack: an environment spec in the header, staging's layout, every
  difference from staging explained, module calls only.
- **It kept the rule that the Week 1 agent got wrong.** In Week 1 the agent copied dev's `alarm_emails = []` into
  staging, so alarms could notify nobody (D29). This agent kept the email required, and added a second reason (the
  budget email is how you find out a preview was forgotten). The difference is that the skill pack's environment
  table now says so. **The correction made in Week 1 reached the next agent through the pack.**
- **It didn't skip a gate to save money.** Turning detailed monitoring off fails CKV_AWS_126, so it kept monitoring on
  and said why.
- **It found a cost leak I hadn't written down:** DLM doesn't delete its snapshots when the policy is destroyed, so
  4-hourly snapshots taken during a demo would keep billing after teardown. Its answer (no frequent snapshots, no final
  snapshot, a daily snapshot that normally never fires) fits a same-day environment.
- **It was honest about its limits:** it flagged its own changes outside `envs/preview/`, the deferred OIDC role, that a
  third AWS Budget isn't free, and that the offline plan can't catch the checks that only fire on a live update (D53).

## What I'd correct or follow up

1. **The script edits outside the root.** The skill pack says an environment is "module calls only", but the scripts
   hard-code their list of environments in six places. So adding any environment *requires* editing scripts, and the
   agent did so and disclosed it. The edits are correct and minimal, and I accept them. **Gap in my design, not the
   agent's:** the scripts should accept any `envs/<name>/` that has a `terraform.tfvars`, so a new environment is a new
   folder only. Logged as a follow-up (D55).
2. **The isolation check covers one other environment.** `app-deploy` takes a single `other_env_prefix`. Preview proves it
   can't read staging, but nothing proves dev or staging can't read `/bos-preview`. The IAM policy is per-prefix, so they
   can't, but the live check doesn't show it. Follow-up: make it a list of prefixes.
3. **A small cost mismatch.** The header comment says about $1.20/day; the estimate is $1.16/day.
4. **Deferred, correctly:** GitHub OIDC (`bootstrap/main.tf` environments list, `deploy.yml`) and README mention of preview.

## Verdict

**Accepted.** The preview environment is correct, policy-clean, and its trade-offs are explained and defensible.
Nothing it did needed undoing. The run is evidence that the module library and skill pack let a fresh agent write a
correct environment without help, while the plan review, the policy gates and the apply stay with me.

Not done: preview hasn't been deployed. A same-day live test would be `make plan-preview` → `make deploy-preview` →
`make destroy-preview` (about $0.40 for 8 hours), once `envs/preview/backend.hcl` exists.
