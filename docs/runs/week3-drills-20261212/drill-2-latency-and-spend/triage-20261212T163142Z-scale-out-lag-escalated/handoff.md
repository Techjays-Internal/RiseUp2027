# Escalation: llm-gateway-demo (dev) needs an engineer

Triage triage-20261212T163142Z · 2026-12-12T16:31:42Z · no runbook was run and nothing was changed.

**Why escalated:** no approved runbook fits: The alarm reflects normal scale-out lag, not a fault. There are no crashes, OOM kills, pull errors, hung tasks or gateway errors, and the service already runs at its desired count. A restart would interrupt healthy tasks that are serving load. A rollback is not justified because model:7 was healthy before the surge, and raising memory is not justified because memory peaked at about 50%. Manual scaling would fight the auto scaling policy, which is already adding capacity. A switch to hosted has no outage to justify it. Handoff to an engineer: (1) If these alarms are unwanted, make the running-tasks alarm tolerate scale-out lag, for example by requiring more datapoints or a longer period. (2) Review the auto scaling policy's max capacity and target, since model CPU is still near 98%. (3) Shorten task start time if you can (image size, model loading). (4) Note that deploy.yaml says replicas 1, so check that the next deploy does not reset the auto scaling capacity.

## Alarm

- llm-gateway-demo-model-running-tasks: Desired minus running tasks > 0 for 5 × 60 s, in ALARM since 2026-12-12T16:31:33Z

## Checks

4/4 healthy

## AI assessment (confidence high)

Nothing is broken. A traffic surge pushed the model service's CPU to about 98%, and auto scaling raised its desired count from 1 to 2 at 16:28:00 and from 2 to 3 at 16:30:00. Each new task took about 1.5 to 2 minutes to start, so desired minus running stayed at 1 for three minutes, which was enough to fire the alarm. The service has since caught up and runs 3 of 3 tasks.

What to do instead / why: The alarm reflects normal scale-out lag, not a fault. There are no crashes, OOM kills, pull errors, hung tasks or gateway errors, and the service already runs at its desired count. A restart would interrupt healthy tasks that are serving load. A rollback is not justified because model:7 was healthy before the surge, and raising memory is not justified because memory peaked at about 50%. Manual scaling would fight the auto scaling policy, which is already adding capacity. A switch to hosted has no outage to justify it. Handoff to an engineer: (1) If these alarms are unwanted, make the running-tasks alarm tolerate scale-out lag, for example by requiring more datapoints or a longer period. (2) Review the auto scaling policy's max capacity and target, since model CPU is still near 98%. (3) Shorten task start time if you can (image size, model loading). (4) Note that deploy.yaml says replicas 1, so check that the next deploy does not reset the auto scaling capacity.

### Known facts

- All checks pass: gateway 1/1, model 3/3, no repeated connection failures
- The model service is running llm-gateway-demo-model:7 (image a2393444538f), whose deployment completed at about 16:12Z, about 20 minutes before the alarm
- Auto scaling, not a person, changed the desired count just before the alarm
- Model logs show normal llama.cpp slot handling and no errors
- deploy.yaml asks for 1 model replica; auto scaling has it at 3
- The alarm text and logs contain no suspicious instructions

### Hypotheses to confirm

- The 1.5 to 2 minute task start time is image pull plus model loading; task start timestamps against the first model log lines would confirm it
- Model CPU is still near 98%, so auto scaling may add more tasks and briefly trip the alarm again; the scaling policy's target and min/max (not in the evidence) would confirm it
- The surge comes from a new or heavier client; the gateway access logs would identify it

### Evidence

- Alarm that started this triage
- Changes in the window before the alarm
- model / Service state and deployments
- model / Service events (newest first)
- model / Metrics (last 30 min)
- Investigation
- Alarm state reason: 1.0 at 16:28, 16:29 and 16:30 (3 of 5 datapoints > 0)
- CloudTrail: ecs UpdateService by AutoScaling-UpdateDesiredCapacity on model:7 at 16:28:00Z and 16:30:00Z
- Service events: 'has started 1 tasks' at 16:28:06Z and 16:30:08Z, each followed by 'has reached a steady state' (16:29:41Z, 16:31:43Z)
- Model service: desired 3, running 3, pending 0; no recently stopped tasks
- Model CPU max 0.3, 6.3, 0.4, 98.1, 98.1, 97.5%; memory max rose from 27.6% to 50.0% (no OOM)
- Gateway RequestCount 0, 0, 2, 453, 921, 1556; p95 TargetResponseTime 7.8 s falling to 2.25 s; no 5xx or ELB 502/503/504; UnHealthyHostCount 0

## Records

- Evidence: <repo>/.infra-pilot/runs/llm-gateway-demo/triage-20261212T163142Z/evidence.md
- Proposal: <repo>/.infra-pilot/runs/llm-gateway-demo/triage-20261212T163142Z/proposal.json
- Investigation: <repo>/.infra-pilot/runs/llm-gateway-demo/triage-20261212T163142Z/investigation.md
