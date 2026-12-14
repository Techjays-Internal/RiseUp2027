# Escalation: llm-gateway-demo (dev) needs an engineer

Triage triage-20261214T062658Z · 2026-12-14T06:26:58Z · no runbook was run and nothing was changed.

**Why escalated:** confidence is low for ecs-rollback-task-definition service=model

## Alarm

- llm-gateway-demo-model-running-tasks: Desired minus running tasks > 0 for 5 × 60 s, in ALARM since 2026-12-14T06:23:56Z

## Checks

3/4 healthy; failing: model

## AI assessment (confidence low)

Task definition llm-gateway-demo-model:10 was registered and rolled out outside infra-pilot at 06:12:29–30Z, 11 minutes before the alarm. It gives the `model` container a hard memory limit of 256 MiB. Every :10 task is OOM-killed (exit 137) while loading /models/model.gguf, so the service runs 0 of 1 tasks. Revision :8 was healthy, but the rollback runbook would probably move to :9, whose health is unknown.

Proposed but NOT run: ecs-rollback-task-definition service=model

What to do instead / why: The failures started with :10, which was registered outside the deploy pipeline and adds a 256 MiB container hard limit. That causes the OOM kills, and :8 ran healthy before it, so rolling back is the right kind of fix.

The other runbooks do not fit:
- **ecs-raise-memory:** task memory is already 4096 MiB, the runbook maximum. The fault is a configuration change, not an undersized intended configuration.
- **Restart or llm-restart-model:** these would rerun :10 and hit the same OOM.
- **ecs-scale-service:** desired is already 1.
- **llm-switch-to-hosted:** it is premature while a smaller fix exists.

I set confidence to `low` because the rollback runbook targets the newest ACTIVE revision older than :10. That is probably :9, which the same operator rolled back from at 05:53, and its health and status are unknown.

The engineer should:
1. Check whether :9 is ACTIVE and how it is configured.
2. If :9 has the problem too, run `aws ecs update-service --task-definition llm-gateway-demo-model:8`, or redeploy through infra-pilot to restore the deploy.yaml configuration with no 256 MiB container limit.
3. Follow up with the person who made the console or CLI changes at 05:38 and 06:12 (actor redacted).

No suspicious instructions appeared in the evidence.

### Known facts

- Alarm llm-gateway-demo-model-running-tasks has been in ALARM since 06:23:56Z (desired minus running = 1); the model check shows 0/1
- The image is unchanged: model:176d1619ce80 has the same digest as the approved deploy run 20261214T043856Z
- deploy.yaml (service_spec) sets model cpu 2048, memory 4096 MiB, replicas 1, with no 256 MiB container limit
- The only stopped :8 task exited 0 with ServiceSchedulerInitiated (replaced by a deployment, not a crash); the last steady state was 11:28:06 +05:30, on :8
- Logs show a startup loop about every 100 s that reaches "load_model: loading model '/models/model.gguf'" and never logs that the model finished loading
- Task memory is already 4096 MiB, the ecs-raise-memory maximum

### Hypotheses to confirm

- ecs-rollback-task-definition moves to the newest ACTIVE revision older than :10. That is probably :9, not :8, unless :9 was deregistered. :9 was deployed at 05:38 and replaced by :8 at 05:53, so it may be bad (would be confirmed by `aws ecs describe-task-definition` on :9 for its status and container memory, and by its stopped-task history)
- About 1.29 GB of memory use (31.4% of 4096 MiB) was the healthy :8 footprint, roughly 5x the 256 MiB limit (would be confirmed by the :8 container memory settings)
- The out-of-band changes (:9, :10) were manual edits in the console or CLI (would be confirmed by asking the redacted actor)

### Evidence

- Alarm that started this triage
- Changes in the window before the alarm
- model / Service state and deployments
- model / Current task definition
- model / Recently stopped tasks
- model / Container logs (last 50 lines, 30 min)
- model / Metrics (last 30 min)
- Investigation
- Current task definition llm-gateway-demo-model:10: container model "hard memory limit 256 MiB, reservation 0 MiB" (task memory 4096 MiB)
- Four :10 tasks stopped with "EssentialContainerExited", container model "exit 137 OutOfMemoryError: container killed due to memory usage"
- 06:12:29Z RegisterTaskDefinition llm-gateway-demo-model:10 and 06:12:30Z UpdateService by <redacted-email> (not infra-pilot), 11m before the alarm
- Service state: desired 1, running 0, pending 1; PRIMARY :10 rollout IN_PROGRESS, 1 failed task; ACTIVE :8 rollout COMPLETED
- 05:38:34Z RegisterTaskDefinition :9 and UpdateService to :9; 05:53:19Z UpdateService back to :8
- MemoryUtilization max 31.396–31.445% of 4096 MiB before the crash loop, then 1.05%

## Records

- Evidence: <repo>/.infra-pilot/runs/llm-gateway-demo/triage-20261214T062658Z/evidence.md
- Proposal: <repo>/.infra-pilot/runs/llm-gateway-demo/triage-20261214T062658Z/proposal.json
- Investigation: <repo>/.infra-pilot/runs/llm-gateway-demo/triage-20261214T062658Z/investigation.md
