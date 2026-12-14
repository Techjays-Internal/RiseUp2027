# Escalation: llm-gateway-demo (dev) needs an engineer

Triage triage-20261212T154157Z · 2026-12-12T15:41:57Z · runbook ecs-scale-service service=model count=1 RAN (approved by infra-pilot (delegated by owner) (delegated)) and did not heal the deployment; nothing is retried.

**Why escalated:** hard stop after ecs-scale-service: re-verify failed; still unhealthy: gateway, gateway

## Alarm

- llm-gateway-demo-model-no-running-tasks: Maximum RunningTaskCount < 1 for 5 × 60 s, in ALARM since 2026-12-11T20:04:16Z

## Checks

1/4 healthy; failing: gateway, model, gateway

## AI assessment (confidence medium)

The model ECS service was scaled to desired count 0 by hand. A manual UpdateService call on llm-gateway-demo/model at 2026-12-11T19:56:02Z, made by the owner's IAM user outside the infra-pilot deploy, did this. deploy.yaml asks for 1 replica, so the service has 0 running tasks and the alarm fired. Separately, the gateway's load balancer only accepts inbound traffic from <operator-ip>/32, so the external checks time out.

What to do instead / why: The model has desired 0 and no crash signals, so this is not an OOM kill, a bad image or a hung process. Restart, memory and rollback runbooks don't apply. Revision 6 deployed healthy and only stopped after the manual UpdateService. ecs-scale-service with count 1 is the smallest fix, and it matches the 1 replica deploy.yaml asks for. llm-scale-gateway and llm-switch-to-hosted don't fit: the gateway is healthy and scaling the model restores local serving. Confidence is medium because the owner may have scaled the model down on purpose (dev cost); the approver should confirm with them first. Handoff for the gateway check failures: the infra-pilot-managed ALB security group sg-0815597b530e97c5f only allows tcp/80 from <operator-ip>/32. An engineer should widen the inbound rule in Terraform/deploy.yaml to include the health checker's and clients' source ranges. This is an infrastructure change, not a runbook. They should also check what the 19:45:17Z ModifyLoadBalancerAttributes call changed.

### Known facts

- deploy.yaml asks for model replicas 1; the service now has desired 0
- The last deploy, run 20261211T192225Z, was recorded as deployed and healthy at 19:43:17Z, and the model:6 rollout completed
- A manual UpdateService on the model service at 19:56:02Z was followed 10 s later by a task stop and then steady state
- Gateway is 1/1 running, target 10.40.2.167:4000 is healthy, /health/liveliness returns 200, CPU about 2%, memory about 48%
- The ALB is internet-facing and active, but only <operator-ip>/32 may reach port 80; RequestCount is 0 and there are no ELB 5xx errors
- No suspicious instruction text was found in the alarm, logs or events

### Hypotheses to confirm

- The 19:56:02Z UpdateService set desiredCount to 0. CloudTrail request parameters are not read, so this is inferred from desired 0 and the task stop that followed. The owner or the CloudTrail requestParameters would confirm it.
- The scale-down may have been deliberate, for example to save cost in dev. The owner should confirm before approving the scale-up.
- The health checker's source IP is not <operator-ip>, so the security group blocks it. The checker's egress IP would confirm this.
- The ModifyLoadBalancerAttributes call at 19:45:17Z is unrelated, but its parameters are unknown.

### Evidence

- Alarm that started this triage
- Changes in the window before the alarm
- model / Service state and deployments
- model / Service events (newest first)
- gateway / Load balancer metrics for targetgroup/llm-gateway-demo-gateway-tg/a24acfdd98704292
- Investigation
- model: desired 0 · running 0 · pending 0; llm-gateway-demo-model:6 is PRIMARY, rollout COMPLETED, 0 failed tasks
- CloudTrail: ecs UpdateService on llm-gateway-demo, model at 2026-12-11T19:56:02Z, 8m before the alarm, by the owner's IAM user (not the infra-pilot deploy)
- Event at 01:26:12+05:30 (19:56:12Z): "has stopped 1 running tasks: (task 33573ce9...)", followed only by repeated "has reached a steady state"
- Alarm state reason: "[0.0 (11/12/26 19:56:00)] was less than the threshold (1.0)"
- No stopped-task reasons, no exit codes, no OOM or pull errors, no model logs or metrics
- ALB security group sg-0815597b530e97c5f inbound: only tcp/80 from <operator-ip>/32; gateway RequestCount is 0, the target is healthy and checks fail with "context deadline exceeded"

## Records

- Evidence: <repo>/.infra-pilot/runs/llm-gateway-demo/triage-20261212T154157Z/evidence.md
- Proposal: <repo>/.infra-pilot/runs/llm-gateway-demo/triage-20261212T154157Z/proposal.json
- Investigation: <repo>/.infra-pilot/runs/llm-gateway-demo/triage-20261212T154157Z/investigation.md
- Steps and re-verify: <repo>/.infra-pilot/runs/llm-gateway-demo/triage-20261212T154157Z/actions.log, <repo>/.infra-pilot/runs/llm-gateway-demo/triage-20261212T154157Z/result.json
