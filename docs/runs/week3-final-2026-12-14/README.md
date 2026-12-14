# Week 3 final runs, 2026-12-14: owner-run live test (typed approvals only)

Records of every run of `llm-gateway-demo` from `20261214T043840Z`, copied by `scripts/collect-final-runs-evidence.sh` from `.infra-pilot/runs/`. Account IDs, load balancer hostnames and public IPs are redacted. Every approval below was checked to be a typed human approval (`terminal` or `tui`, no delegation); the collector refuses to write this folder otherwise.

## Drills

| Drill | Step | Started by | Alarm | Root cause | Confidence | Runbook | Approver method | MTTR (alarm → healed) | Alarm → OK | Fault → healed | Healed | Alarm back to OK |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| manual | escalated (no runbook) | `watch` (watch-20261214T045401Z) | `llm-gateway-demo-gateway-healthy-hosts, llm-gateway-demo-gateway-no-running-tasks` | Nothing is broken now. Both alarms were (re)configured during deploy run 20261214T043856Z (AlarmConfigurationUpdatedTimestamp 04:47:50Z) with TreatMissingData=breaching. They went from INSUFFICIENT_DATA straight to ALARM on 5 periods with no data, while the gateway was being replaced by revision :7. There was also a short real gap of about 2 minutes with zero running gateway tasks during the rollout. The gateway and model have been healthy since about 04:50. | high | `none` | none | n/a | n/a | n/a | no | n/a (escalated, nothing changed) |
| drill1-model-down | decline | `watch` (watch-20261214T051827Z) | `llm-gateway-demo-model-no-running-tasks` | The ECS service `model` was set to desired count 0 by an UpdateService call at 2026-12-14T05:09:12Z that kept task definition :8. The scheduler then stopped the only task cleanly (exit 0), so the model has no running tasks. It did not crash, run out of memory or fail to load. | high | `ecs-scale-service service=model count=1` | declined (typed no) | n/a | n/a | n/a | declined | n/a (declined) |
| drill1-model-down | heal | script: `triage --alarm` after the decline | `llm-gateway-demo-model-no-running-tasks` | The model service's desired count is 0, so no model task is running. The model server did not crash. The scheduler stopped the only task right after an `ecs UpdateService` call at 05:09:12Z, which most likely set desired count to 0. With no running task, the RunningTaskCount < 1 alarm fired at 05:18:00Z. | high | `ecs-scale-service service=model count=1` | terminal | 12.5 min | 12.9 min | 21.3 min | yes | OK at 2026-12-14T05:30:53Z |
| drill2-latency | heal | `watch` (watch-20261214T054426Z) | `llm-gateway-demo-gateway-response-time-p95` | Task definition llm-gateway-demo-model:9 was registered and rolled out at 05:38:34–36Z, 5 minutes before the alarm. It was not part of the infra-pilot deploy run 20261214T043856Z. It cut the model task's CPU from 2048 (revision :8 and deploy.yaml) to 512, with the same image and memory. Since then the llama.cpp server runs at about 97% CPU and generates about 1 token/s, so the gateway's p95 TargetResponseTime is about 9–11s. | medium | `ecs-rollback-task-definition service=model` | terminal | 20.6 min | 26.6 min | 25.7 min | yes | OK at 2026-12-14T06:10:22Z |
| drill3-bad-deploy | decline | `watch` (watch-20261214T062358Z) | `llm-gateway-demo-model-no-running-tasks` | Task definition llm-gateway-demo-model:10 was registered and rolled out outside infra-pilot at 06:12:29Z, 11 minutes before the alarm. It caps the model container at a 256 MiB hard memory limit, so llama.cpp is OOM-killed (exit 137) while loading /models/model.gguf and the service crash-loops with RunningTaskCount at 0. Revision :8 uses the same image and 4096 MiB task memory with no container cap, and was the last stable revision. | medium | `ecs-rollback-task-definition service=model` | declined (typed no) | n/a | n/a | n/a | declined | n/a (declined) |
| model-oom | escalated (no runbook) | `watch` (watch-20261214T062653Z) | `llm-gateway-demo-model-running-tasks` | Task definition llm-gateway-demo-model:10 was registered and rolled out outside infra-pilot at 06:12:29–30Z, 11 minutes before the alarm. It gives the `model` container a hard memory limit of 256 MiB. Every :10 task is OOM-killed (exit 137) while loading /models/model.gguf, so the service runs 0 of 1 tasks. Revision :8 was healthy, but the rollback runbook would probably move to :9, whose health is unknown. | low | `ecs-rollback-task-definition service=model` | none | n/a | n/a | n/a | no | n/a (escalated, nothing changed) |
| drill3-bad-deploy | heal | script: `triage --alarm` after the decline | `llm-gateway-demo-model-no-running-tasks` | Task definition llm-gateway-demo-model:10 was registered and rolled out with UpdateService at 06:12:29–30Z by a person, outside infra-pilot. In :10 the model container has a hard memory limit of 256 MiB inside a 4096 MiB task. Every model task on :10 is OOM-killed (exit 137) while llama.cpp loads /models/model.gguf, so the service restarts in a loop and RunningTaskCount drops to 0. | high | `ecs-rollback-task-definition service=model` | terminal | 22.4 min | 22.7 min | 32.9 min | yes | OK at 2026-12-14T06:45:42Z |

MTTR (alarm → healed) runs from the alarm's state change to ALARM (`state_changed` in the triage's `result.json`) to the end of the healing triage (runbook and re-verify, the last entry of its `trace.jsonl`). The runner waits for the guardrails cooldown (10 min between runbooks) before triage, which is included. Alarm → OK runs from the same state change to the time recorded in `drills.tsv` (`alarm_ok`) when the script's `watch --once` poll, repeated every 30 s, first saw the alarm out of ALARM; it is accurate to that poll interval.

**How each triage started.** Five triages were started by `infra-pilot watch` when an alarm entered ALARM (the `watch-*` run 4–5 s before each). The heals of drills 1 and 3 were started by `scripts/week3-final-runs.sh` with `infra-pilot triage llm-gateway-demo --alarm <alarm>` on the alarm that was still firing after the owner's decline, because `watch` starts a triage only once per entry into ALARM; the script ran it after its guardrails cooldown and rate check. The script then confirmed each alarm back to OK with `watch --once` polls (column "Alarm back to OK").

## Deliberate decline (nothing changed)

| Triage | Proposed runbook | Outcome | Approval | Steps run | actions.log |
|---|---|---|---|---|---|
| [triage-20261214T051832Z](runs/triage-20261214T051832Z/result.json) | `ecs-scale-service` | not approved: approval declined | none | 0 | 10 read-only command(s), 0 change(s) |
| [triage-20261214T062402Z](runs/triage-20261214T062402Z/result.json) | `ecs-rollback-task-definition` | not approved: approval declined | none | 0 | 12 read-only command(s), 0 change(s) |

The declined triage still ran its read-only checks and the read-only prepare step (logged in actions.log); no approval was recorded and no runbook step ran.

## Approvals

| Run | Kind | What | Method | Approved at (UTC) | Fingerprint | Binding check |
|---|---|---|---|---|---|---|
| [20261214T043856Z](runs/20261214T043856Z/approval.json) | deploy/destroy | approve | tui | 2026-12-14 04:44:55 | `19196cc515ed9dc6…` | match (run.json plan) |
| [fault-20261214T050147Z](runs/fault-20261214T050147Z/approval.json) | fault | demo fault model-down | terminal | 2026-12-14 05:09:09 | `3506202730b1f669…` | match (scenario, service, executed step) |
| [triage-20261214T052234Z](runs/triage-20261214T052234Z/approval.json) | triage | ecs-scale-service service=model count=1 | terminal | 2026-12-14 05:25:21 | `f3078e6eaad2bc30…` | match; executed steps = approved steps |
| [fault-20261214T053547Z](runs/fault-20261214T053547Z/approval.json) | fault | demo fault model-slow | terminal | 2026-12-14 05:38:33 | `92aaa4876443d7d3…` | match (scenario, service, executed step) |
| [triage-20261214T054431Z](runs/triage-20261214T054431Z/approval.json) | triage | ecs-rollback-task-definition service=model | terminal | 2026-12-14 05:53:14 | `e14df41abcba5999…` | match; executed steps = approved steps |
| [fault-20261214T061050Z](runs/fault-20261214T061050Z/approval.json) | fault | demo fault model-oom | terminal | 2026-12-14 06:12:27 | `cafd05eebba3f04e…` | match (scenario, service, executed step) |
| [triage-20261214T063622Z](runs/triage-20261214T063622Z/approval.json) | triage | ecs-rollback-task-definition service=model | terminal | 2026-12-14 06:41:15 | `fedecb0a1a14de54…` | match; executed steps = approved steps |
| [20261214T085338Z](runs/20261214T085338Z/approval.json) | deploy/destroy | approve | tui | 2026-12-14 08:56:02 | `8c0855867dac4acf…` | match (run.json plan) |

## All runs in the window

| Run | Kind | Outcome |
|---|---|---|
| [20261214T043856Z](runs/20261214T043856Z/) | deploy/destroy | deployed and healthy |
| [watch-20261214T045401Z](runs/watch-20261214T045401Z/) | watch |  |
| [triage-20261214T045405Z](runs/triage-20261214T045405Z/) | triage | escalated: no approved runbook fits: The two alarms are deploy artifacts. They were (re)created during the rollout and treat missing data as breaching. Every se |
| [fault-20261214T050147Z](runs/fault-20261214T050147Z/) | fault |  |
| [watch-20261214T051827Z](runs/watch-20261214T051827Z/) | watch |  |
| [triage-20261214T051832Z](runs/triage-20261214T051832Z/) | triage | not approved: approval declined |
| [triage-20261214T052234Z](runs/triage-20261214T052234Z/) | triage | healed by ecs-scale-service |
| [fault-20261214T053547Z](runs/fault-20261214T053547Z/) | fault |  |
| [watch-20261214T054426Z](runs/watch-20261214T054426Z/) | watch |  |
| [triage-20261214T054431Z](runs/triage-20261214T054431Z/) | triage | healed by ecs-rollback-task-definition (checks pass); alarm(s) pending clear: llm-gateway-demo-gateway-response-time-p95 (not confirmed: watch with infra-pilot  |
| [fault-20261214T061050Z](runs/fault-20261214T061050Z/) | fault |  |
| [watch-20261214T062358Z](runs/watch-20261214T062358Z/) | watch |  |
| [triage-20261214T062402Z](runs/triage-20261214T062402Z/) | triage | not approved: approval declined |
| [watch-20261214T062653Z](runs/watch-20261214T062653Z/) | watch |  |
| [triage-20261214T062658Z](runs/triage-20261214T062658Z/) | triage | escalated: confidence is low for ecs-rollback-task-definition service=model |
| [triage-20261214T063622Z](runs/triage-20261214T063622Z/) | triage | healed by ecs-rollback-task-definition |
| [20261214T085338Z](runs/20261214T085338Z/) | deploy/destroy | destroyed |

## Other evidence

- [llmops/bench-matrix-aws-matrix.json](llmops/bench-matrix-aws-matrix.json)
- [llmops/bench-matrix-aws-matrix.md](llmops/bench-matrix-aws-matrix.md)
- [llmops/cold-start-gateway-aws.json](llmops/cold-start-gateway-aws.json)
- [llmops/cold-start-model-aws.json](llmops/cold-start-model-aws.json)
- [sweep.txt](sweep.txt)
- [drills.tsv](drills.tsv): the runner's own log, kept as written. Its fourth column on `triage` lines is the step the
  runner started (`decline` or `heal`), not the outcome: `triage-20261214T062402Z` is logged as `heal`, but the owner
  declined it at the prompt (`result.json`: "not approved: approval declined"; table above). The heal of drill 3 is
  `triage-20261214T063622Z`.
- [alarms-baseline.tsv](alarms-baseline.tsv)
- [load/load-drill2-20261214T053836Z.log](load/load-drill2-20261214T053836Z.log)

Owner review notes and sign-off: [OWNER-REVIEW.md](OWNER-REVIEW.md).
