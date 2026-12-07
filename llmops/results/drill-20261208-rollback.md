# Live rollback drill on the hardened stack (8 Dec 2026)

Fault `model-oom` (registers a model revision with a 256 MiB container limit) → `infra-pilot triage` (read-only investigation) → runbook `ecs-rollback-task-definition` under a one-run delegated approval → re-verify. Quality canary before and after. Raw output below (paths shortened, account and addresses masked).

| Step | Result |
|---|---|
| Before | `llm-gateway-demo-model:3`, 1/1 running; canary macro F1 0.921, PASS |
| 6:25 PM fault | service rolled to `:4` (256 MiB containers) → 0/1 running, `exit 137 OutOfMemoryError` |
| 6:27 PM triage | checks 3/4 (model unhealthy); 3 read-only steps, 0 tool errors; root cause: revision registered outside the pipeline with a 256 MiB container limit; runbook `ecs-rollback-task-definition`, confidence high |
| 6:31 PM runbook | `:4 → :3`, service stable; re-verify **4/4 healthy (before 3/4)** |
| After | `:3`, 1/1 running; canary PASS again |

```
06:24 PM BEFORE: llm-gateway-demo-model:3	1	1
06:25 PM FAULT model-oom
  Approved by delegation: Neville 2026-12-08: Week 1+2 plan, live check of the hardened stack (deploy, verify, rollback test, destroy)
  ⚡ model-oom: service rolling to llm-gateway-demo-model:4 (256 MiB containers)
  Next: infra-pilot triage llm-gateway-demo
  Record: <repo>/.infra-pilot/runs/llm-gateway-demo/fault-20261208T125505Z
06:27 PM AFTER FAULT: llm-gateway-demo-model:4	0	1
06:27 PM TRIAGE start
  Triage llm-gateway-demo (dev · aws/serverless-container)
  ✗ checks    3/4 healthy · unhealthy: model
  ✓ evidence  1 service(s): <repo>/.infra-pilot/runs/llm-gateway-demo/triage-20261208T125745Z/evidence.md
     1. service_spec service=model
     2. aws_read command=ecs describe-task-definition --task-definition llm-gateway-demo-model:3
     3. finish
  ✓ investigate 3 step(s), 0 tool error(s), stopped by finish
  ✓ triage    ecs-rollback-task-definition (confidence high)
  Root cause  Task definition revision llm-gateway-demo-model:4 was registered after the last deploy, outside the pipeline. It adds a hard memory limit of 256 MiB to the model container. That is far too little to load the GGUF model, so the container is OOM-killed at startup and the model service has 0 of 1 tasks running.
              • Stopped task on :4: "EssentialContainerExited", container model "exit 137 OutOfMemoryError: container killed due to memory usage"
              • Current revision :4 (registered 18:25:08 +05:30, which is 12:55Z): container model "hard memory limit 256 MiB, reservation 0 MiB"
              • Revision :3 (status ACTIVE) has the same image (model:f6dd6300618a), the same task size (cpu 2048, memory 4096) and no container-level memory limit
              • The last deploy was approved at 12:16:21Z and was healthy. :4 was registered about 39 minutes later and was not in deploy.yaml, which asks for 4096 MiB at the task level and sets no container limit
              • Revision :3 served requests until 12:53:52Z (slot/print_timing lines). Task MemoryUtilization was about 35–39% of 4096 MiB, roughly 1.4–1.6 GiB, far more than 256 MiB
              • New container: "loading model '/models/model.gguf'" at 12:57:01, then "cleaning up before exit...". Deployment :4 shows 0/1 running, 1 failed task, rollout IN_PROGRESS
  Runbook     ecs-rollback-task-definition (risk: approval) service=model
  Will do     1. roll back ECS service model from llm-gateway-demo-model:4 to llm-gateway-demo-model:3 (the previous ACTIVE revision)
              2. wait up to 300s until ECS service model is stable
  Expected    The model service moves back to llm-gateway-demo-model:3, which has no container memory limit, so the container can use the full 4096 MiB of task memory. The model should load and the task should stay up. After that, the model check should show 1/1 running, with no new exit 137 stops, and gateway requests to the local model should succeed again.
  Confidence  high
  Approved by delegation: Neville 2026-12-08: Week 1+2 plan, live check of the hardened stack (deploy, verify, rollback test, destroy)
  Approved by claude (delegated) (delegated). Running ecs-rollback-task-definition…
    1. ok        ecs.rollback_task_definition llm-gateway-demo-model:4 -> llm-gateway-demo-model:3
    2. ok        ecs.wait_stable stable
  ✓ runbook   2 step(s)
  ✓ re-verify 4/4 healthy (before 3/4)
  ✔ llm-gateway-demo healed by ecs-rollback-task-definition
  Record: <repo>/.infra-pilot/runs/llm-gateway-demo/triage-20261208T125745Z
06:32 PM TRIAGE rc=0
06:33 PM AFTER ROLLBACK: llm-gateway-demo-model:3	1	1
```
