# Owner review: Week 3 final runs, 2026-12-14

Review of the run in which the owner typed every approval and decline (evidence window from `20261214T043840Z`).
These notes were drafted with an AI assistant at the owner's request, from the run records in this folder and
the terminal output the owner shared during the run; the owner accepted them (section 6). No approval in this run
was delegated or automatic: every `yes` and `no` was typed by the owner at the terminal.

## 1. Drills I approved or declined

| Drill | Step | Runbook | Method | Healed | What I checked before typing | Agree with the root cause? |
|---|---|---|---|---|---|---|
| after deploy | escalated (no runbook) | `none` | none | n/a | Nothing to approve: two gateway alarms created with missing-data-as-breaching fired during the rollout; triage found every service healthy and escalated | Yes: deploy artefact, not an outage |
| drill1-model-down | decline | `ecs-scale-service service=model count=1` | declined (typed no) | declined | Root cause named my own fault (UpdateService to desired 0 at the fault time), not a crash or OOM; proposal matched the expected runbook | Yes |
| drill1-model-down | heal | `ecs-scale-service service=model count=1` | terminal | yes | Same root cause; "Will do" was one step, desired count 0 → 1 on `model` | Yes |
| drill2-latency | heal | `ecs-rollback-task-definition service=model` | terminal | yes | Root cause named revision :9 (CPU 2048 → 512, 1 thread) registered outside the pipeline, CPU ~97 %, ~1.4 tokens/s; "Will do" was :9 → :8; confidence medium, with the task replacement named as a partial cause | Yes |
| drill3-bad-deploy | decline | `ecs-rollback-task-definition service=model` | declined (typed no) | declined | Root cause was right (:10, 256 MiB, exit 137), but the target was :9, drill 2's slow revision; the agent flagged this in its hypotheses. Declined | Root cause yes; target no |
| drill3 (watch) | escalated (no runbook) | `ecs-rollback-task-definition service=model` | none | n/a | A second model alarm (running tasks below desired) started a triage through `watch` 28 s after the declined triage ended; it escalated on low confidence and changed nothing | Yes |
| drill3-bad-deploy | heal | `ecs-rollback-task-definition service=model` | terminal | yes | After the fix, "Will do" read :10 → :8, skipping :9 and :4; confidence high | Yes |

## 2. What I checked

- Deploy plan: create-only (+76, 0 change, 0 delete), 0 blocking gate findings, AI review low risk, ALB limited to
  my /32 (confirmed at the prompt), built-in estimate about $4.62/day while running.
- Each fault: the "Will do" line named service `model` and the change I expected (desired count 0; CPU 512 with
  1 thread; 256 MiB container limit), with the current revision kept ACTIVE for rollback.
- Each triage: the alarm, the evidence (CloudTrail change before the alarm, stopped-task reasons, container logs,
  CPU/memory, p95), the exact steps and the confidence. I read the hypotheses as well as the root cause; that is
  where drill 3's wrong rollback target was flagged.
- After each runbook: re-verify 4/4 healthy and the alarm back to OK (drill 1 at 11:00 AM, drill 2 at 11:40 AM,
  drill 3 at 12:15 PM IST).
- Destroy and sweep: destroy removed the stack; the sweep checked each tagged resource directly and found none
  live. Only KMS keys remain, scheduled for deletion. The Terraform state bucket was emptied and deleted afterwards.

## 3. The deliberate decline

- Why I declined (drill 1): to prove a declined runbook changes nothing.
- What I verified afterwards: no approval recorded, outcome "not approved: approval declined", `actions.log` with
  10 read-only commands and 0 changes, model still at desired 0 / running 0.
- Drill 3's decline was not planned: the proposed target was a known-bad revision. Its record also shows
  12 read-only commands and 0 changes.

## 4. What I would change

- In the agent or runbooks: the rollback runbook picked "the newest older ACTIVE revision", which was a revision
  an earlier approved rollback had already left. Fixed during the run: it now skips such revisions and says so on
  the approval screen (`internal/runbook/history.go`, tests in `internal/runbook/actions_test.go`). Better still
  would be deregistering a revision once it has been rolled back from.
- In the alarms or thresholds: the new gateway alarms treat missing data as breaching and fire on every deploy;
  they should treat missing data as not breaching, or be created after the rollout. Under 3-parallel load the
  p95 stayed high for about 12 minutes during the rollback, because the model reloads (about 105 s cold start)
  while traffic queues; the model needs headroom or a hosted fallback during replacement.
- In this runbook procedure: keep the laptop awake for the whole run (`caffeinate`). It slept for about
  12 minutes during the bench, which made one bench row not comparable; the bench now flags host sleep.
  The final-runs script had three bugs that the delegated drills did not hit (a checkout path with spaces,
  `aws logs tail` counted as a change, resume after an interruption); all three are fixed with regression tests.

## 5. Risks I accepted

- Plain-HTTP listener on the ALB, limited to my /32, for a dev test of about four hours; destroyed the same day.
- Nova Pro was throttled by the account's Bedrock quota during the bench (20 % / 56 % / 67 % HTTP 429 at 1 / 4 / 8
  in parallel). Recorded as a finding, not retried.

## 6. Sign-off

| Field | Value |
|---|---|
| Reviewed by | neville0511 (owner; typed every approval and decline in this run) |
| Date and time | 14 Dec 2026, 3:00 PM IST |
| Decision | Accepted as Week 3 live evidence: three drills healed with typed approvals, two declines changed nothing, and the one wrong proposal was caught at the approval gate and fixed |
