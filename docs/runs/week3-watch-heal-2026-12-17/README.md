# Week 3 live run, 2026-12-17: heal started by the alarm, confirmed by the agent (typed approvals only)

**What this run adds to the 14 Dec final runs** ([`../week3-final-2026-12-14/`](../week3-final-2026-12-14/README.md)):

- **The heal was started by the alarm.** `infra-pilot watch` saw `llm-gateway-demo-model-no-running-tasks` go to
  ALARM and started the triage itself (`watch-20261217T093314Z` → `triage-20261217T093318Z`); the owner approved
  that triage's proposal at the terminal. On 14 Dec the heals of drills 1 and 3 came from the script's
  `triage --alarm` after the watch-started triage was declined.
- **The agent confirmed the alarm cleared.** The triage's own re-verify saw the alarm back to OK (no
  `alarm_pending` in `result.json`); on 14 Dec drill 2 ended with the alarm still pending.
- **The final agent code ran live**: the same agent code as `main` at `9c9bef6` (the commits after it change only the
  eval command and add eval results and docs), with the approval read from the controlling terminal and the rate
  re-check under a per-app lock (stage 6c, whose claim record is the first `result.json` write).
- **A gate stopped a bad plan.** The first deploy (`20261217T064440Z`) redrafted the spec with AI because the
  gateway gained a setting (`LITELLM_CORS_ORIGINS`) since 14 Dec, and the redraft opened the ALB to `0.0.0.0/0`.
  Checkov (CKV_AWS_260) blocked it and the AI review said do not approve; the owner declined, the reviewed
  `deploy.yaml`/`main.tf` were restored (the stored app profile was updated so the scan matches), and the second
  deploy limited the ALB to the operator's /32 again.

Steps run by hand (not the full script): preflight, deploy and alarms with `scripts/week3-final-runs.sh --only`,
then `infra-pilot fault --scenario model-down --service model`, `infra-pilot watch llm-gateway-demo`, then
`--only destroy` and `--only sweep`. No bench step.


Records of every run of `llm-gateway-demo` from `20261217T064200Z`, copied by `scripts/collect-final-runs-evidence.sh` from `.infra-pilot/runs/`. Account IDs, load balancer hostnames and public IPs are redacted. Every approval below was checked to be a typed human approval (`terminal` or `tui`, no delegation); the collector refuses to write this folder otherwise.

## Drills

| Drill | Step | Alarm | Root cause | Confidence | Runbook | Approver method | MTTR (alarm → healed) | Fault → healed | Healed | Alarm back to OK |
|---|---|---|---|---|---|---|---|---|---|---|
| model-down | heal | `llm-gateway-demo-model-no-running-tasks` | The model service's desired count is 0 (deploy.yaml asks for 1). Nothing crashed. The ECS scheduler stopped the only task right after a manual ecs UpdateService call on model at 09:24:35Z, made outside the infra-pilot deploy. That call most likely set desired to 0. With no running tasks, the RunningTaskCount < 1 alarm fired. | high | `ecs-scale-service service=model count=1` | terminal | 7.1 min | 15.7 min | yes | OK during re-verify |

MTTR runs from the alarm's state change to ALARM to the end of the healing triage (runbook and re-verify). In this run there was no earlier runbook, so no cooldown wait.

## Deliberate decline (nothing changed)

No declined triage in this window.

## Approvals

| Run | Kind | What | Method | Approved at (UTC) | Fingerprint | Binding check |
|---|---|---|---|---|---|---|
| [20261217T085937Z](runs/20261217T085937Z/approval.json) | deploy/destroy | approve_with_caution | tui | 2026-12-17 09:08:14 | `58ef33a590fefeb3…` | match (run.json plan) |
| [fault-20261217T092405Z](runs/fault-20261217T092405Z/approval.json) | fault | demo fault model-down | terminal | 2026-12-17 09:24:32 | `3506202730b1f669…` | match (scenario, service, executed step) |
| [triage-20261217T093318Z](runs/triage-20261217T093318Z/approval.json) | triage | ecs-scale-service service=model count=1 | terminal | 2026-12-17 09:35:20 | `f3078e6eaad2bc30…` | match; executed steps = approved steps |
| [20261217T094116Z](runs/20261217T094116Z/approval.json) | deploy/destroy | approve | tui | 2026-12-17 09:42:55 | `9f96b9422441f060…` | match (run.json plan) |

## All runs in the window

| Run | Kind | Outcome |
|---|---|---|
| [20261217T064440Z](runs/20261217T064440Z/) | deploy/destroy | blocked |
| [20261217T085937Z](runs/20261217T085937Z/) | deploy/destroy | deployed and healthy |
| [fault-20261217T092405Z](runs/fault-20261217T092405Z/) | fault |  |
| [watch-20261217T093314Z](runs/watch-20261217T093314Z/) | watch |  |
| [triage-20261217T093318Z](runs/triage-20261217T093318Z/) | triage | healed by ecs-scale-service |
| [20261217T094116Z](runs/20261217T094116Z/) | deploy/destroy | destroyed |

## Other evidence

- [sweep.txt](sweep.txt)
- [alarms-baseline.tsv](alarms-baseline.tsv)

Owner review notes and sign-off: [OWNER-REVIEW.md](OWNER-REVIEW.md).
