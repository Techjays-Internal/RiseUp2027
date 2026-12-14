# Escalation: llm-gateway-demo (dev) needs an engineer

Triage triage-20261214T045405Z · 2026-12-14T04:54:05Z · no runbook was run and nothing was changed.

**Why escalated:** no approved runbook fits: The two alarms are deploy artifacts. They were (re)created during the rollout and treat missing data as breaching. Every service is now running 1/1 with healthy targets, 200 responses, no 5xx errors, no stopped tasks and no resource saturation, so restart, scale, rollback, raise-memory and route-switch runbooks have nothing to fix. Handoff for an engineer (optional):

## Alarm

- llm-gateway-demo-gateway-healthy-hosts: Minimum HealthyHostCount < 1 for 5 × 60 s, in ALARM since 2026-12-14T04:48:21Z
- llm-gateway-demo-gateway-no-running-tasks: Maximum RunningTaskCount < 1 for 5 × 60 s, in ALARM since 2026-12-14T04:49:05Z

## Checks

4/4 healthy

## AI assessment (confidence high)

Nothing is broken now. Both alarms were (re)configured during deploy run 20261214T043856Z (AlarmConfigurationUpdatedTimestamp 04:47:50Z) with TreatMissingData=breaching. They went from INSUFFICIENT_DATA straight to ALARM on 5 periods with no data, while the gateway was being replaced by revision :7. There was also a short real gap of about 2 minutes with zero running gateway tasks during the rollout. The gateway and model have been healthy since about 04:50.

What to do instead / why: The two alarms are deploy artifacts. They were (re)created during the rollout and treat missing data as breaching. Every service is now running 1/1 with healthy targets, 200 responses, no 5xx errors, no stopped tasks and no resource saturation, so restart, scale, rollback, raise-memory and route-switch runbooks have nothing to fix. Handoff for an engineer (optional):
- Set TreatMissingData to notBreaching or missing on these alarms in the infra-pilot alarm definitions, or create the alarms after the rollout completes, so they stop firing on every deploy.
- Check the gateway's deploymentConfiguration (minimumHealthyPercent/maximumPercent) if zero-downtime deploys matter, because RunningTaskCount was 0 for about 2 minutes during the rollout.
- Look at the ModifyTargetGroupAttributes (04:45:09Z) and ModifyLoadBalancerAttributes (04:47:05Z) changes made by the deploy operator.

### Known facts

- Checks: gateway 1/1 OK, model 1/1 OK, both routes OK
- Last deploy run 20261214T043856Z approved 04:44:55Z, deployed and healthy
- Task definitions gateway:7 and model:8 registered 04:45:23Z; gateway deployment created 04:48:01Z
- Alarm TreatMissingData=breaching, AlarmConfigurationUpdatedTimestamp 10:17:50+05:30 (04:47:50Z)
- No recently stopped tasks for gateway or model; gateway memory max 42.969%, model CPU 7.05%, memory 27.393%
- The same INSUFFICIENT_DATA -> ALARM -> OK pattern occurred after alarm creation on 2026-12-11

### Hypotheses to confirm

- The healthy-hosts alarm will clear at its next evaluation, since 3 of the last 5 datapoints are 1.0 (confirmed by describe-alarms showing StateValue OK)
- The roughly 2-minute zero-task gap (RunningTaskCount 0 at 04:49-04:50) likely comes from the gateway deploymentConfiguration (e.g. minimumHealthyPercent=0) or the old task being stopped before the new one was healthy (confirmed by ecs describe-services deploymentConfiguration)
- The gateway CPU max of 109.401% is likely LiteLLM startup (gc.freeze), not sustained load (confirmed by 1-minute CPU datapoints after 04:51)

### Evidence

- Alarm that started this triage
- Changes in the window before the alarm
- Checks
- gateway / Service state and deployments
- gateway / Load balancer target group targetgroup/llm-gateway-demo-gateway-tg/ae9962ca8c25c8db
- model / Service state and deployments
- Investigation
- Alarm state reason: "no datapoints were received for 5 periods and 5 missing datapoints were treated as [Breaching]" (both alarms)
- Alarm history: "Alarm updated from INSUFFICIENT_DATA to ALARM" with oldState reason "Unchecked: Initial alarm creation" at 04:48:21Z
- no-running-tasks alarm now OK: recentDatapoints [0.0,0.0,1.0,1.0,1.0] at 04:54:05Z
- HealthyHostCount Minimum 1.0 at 04:50, 04:51, 04:52, 04:53 (Investigation step 3)
- target 10.40.1.163:4000 healthy; /health/liveliness returns 200 OK repeatedly; no ELB/target 5xx datapoints
- gateway deployment llm-gateway-demo-gateway:7 rollout COMPLETED, steady state at 10:20:50+05:30 (04:50:50Z)

## Records

- Evidence: <repo>/.infra-pilot/runs/llm-gateway-demo/triage-20261214T045405Z/evidence.md
- Proposal: <repo>/.infra-pilot/runs/llm-gateway-demo/triage-20261214T045405Z/proposal.json
- Investigation: <repo>/.infra-pilot/runs/llm-gateway-demo/triage-20261214T045405Z/investigation.md
