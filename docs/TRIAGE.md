# Alert triage (Week 3)

An alarm on the Week 1–2 stack starts a triage that reads logs, metrics and recent deploys,
proposes a root cause and **one** fix from the approved runbooks, and acts only after a human
approves it. When no runbook fits or the AI is not confident, it escalates to an engineer
instead and changes nothing.

```
infra-pilot watch <app>                    # poll CloudWatch alarms; an alarm entering ALARM starts a triage
infra-pilot triage <app> --alarm <name>    # triage one alarm now (read with describe-alarms)
infra-pilot triage <app>                   # manual triage from the health checks (no alarm)
```

## Flow

| Step | What happens | Code |
|---|---|---|
| 1. Alarm | `watch` passes the alarms that fired; `--alarm` reads one. Name, metric, namespace, statistic, dimensions, threshold, comparison, periods, state reason, description and state-change time become the triage's `Alerts`. | `internal/alerts`, `cmd/infra-pilot/watch.go`, `triage.go` |
| 2. Checks | The deploy's health and route checks. A **firing alarm is triaged even when every check passes** (for example a p95 latency alarm); without an alarm, passing checks still end with "nothing to triage". | `internal/triage/triage.go` |
| 3. Evidence | Per service named by the alarm or failing a check: ECS state, deployments, events, task definition, **running image (ECR tag, digest, push time)**, stopped tasks, logs, log signals, metrics, load balancer health and p95. Plus **Changes in the window before the alarm**: CloudTrail write events, ECS deployments and task definition registrations, ECR pushes and the last infra-pilot deploy (approver, git SHA, image digests), each timed relative to the alarm ("18m before the alarm"). | `evidence.go`, `changes.go`, `alert.go` |
| 4. Investigation | Optional read-only tool loop (`runbooks.investigate_steps`), including `recent_changes` and `aws_read cloudtrail lookup-events`; only tools on `templates/guardrails.yaml` `read_only_tools` are offered (both are listed). | `tools.go`, `allowedTools` |
| 5. Proposal | JSON: root cause, evidence, `known_facts`, `hypotheses`, `evidence_refs`, runbook + params, expected effect, `confidence` (high/medium/low), reasoning. Older answers without the three new lists still parse. | `triage.go`, `internal/prompts/triage.md` |
| 6. Decide | Runbook policy (catalogue, runtime, environment, limits) → rejected, **escalate**, or approval. | `triage.go`, `internal/runbook` |
| 7. Approve, run, verify | The approval screen shows the alarm, root cause, steps, confidence, known facts, hypotheses and evidence references. After the runbook the checks run again and, for an alarm-started triage, the alarm state is polled (every 30 s) for up to the alarm's evaluation window (period × evaluation periods + 60 s, at most 10 min). If the checks pass but the alarm has not cleared by then, the result is "healed … alarm(s) pending clear" with `alarm_pending` set: not a failed re-verify, so no guardrails hard stop. | `triage.go`, `cmd/infra-pilot/triage.go` |

## Escalation

The result is an explicit `"action": "escalate"` with `handoff.md` and no action when:

- the AI answers `runbook_id: "none"` (no approved runbook fits: a listener change, an application
  bug, a datastore problem), or
- the proposal is within policy but its confidence is `low` (a missing or unknown confidence is
  treated as low: fail closed), or
- the AI call fails, or
- the guardrails rate limit or cooldown stops the proposal (the policy verdict stays `rejected: … cooldown`).

A fix that no catalogue runbook covers (a listener or code change, a datastore repair) is
deliberately escalated with `handoff.md` and never executed: the agent can change nothing except
through the built-in steps of an approved runbook.

After a guardrails hard stop (a runbook ran and a step or the re-verify failed) `handoff.md` is
written too; it says which runbook ran, and `action` stays `runbook`.

**Spend alarms.** `<app>-gateway-bedrock-spend` is metric math over Bedrock token counts × price.
`internal/alerts` names a metric-math alarm by its evaluated expression's label ("Estimated Bedrock
spend (USD per hour)"), not its first input metric (`InputTokenCount`), and the triage marks it as a
SPEND/COST alarm (`Alert.Kind`): a cost incident, not a token, latency or availability fault.

`handoff.md` lists the alarm, the checks, the AI's root cause and confidence, known facts,
hypotheses to confirm, the runbook that was **not** run, what to do instead, and the record
files. The command exits non-zero (`escalated to an engineer: …`). In the eval suite, `none`
stays the expected `runbook` for fixtures where no runbook fits; `expect.escalate: true` also
requires the escalation.

## Safety of the new evidence

- **Read-only and allowlisted.** The new calls are `cloudtrail lookup-events` and
  `ecr describe-images` (plus the existing `describe-*` reads). `ReadOnlyAWS` allows
  `cloudtrail lookup-events` **only** with infra-pilot's fixed `--query` projection
  (`time, event, source, actor, resources`), so request parameters, which can carry parameter or
  secret values, never leave the AWS CLI. Other projections, `get-query-results` and every
  changing CloudTrail, ECR, ECS, Lambda, ELB, SSM and Secrets Manager operation are denied
  (`TestReadOnlyAWSCloudTrailAndECR`).
- **Untrusted text.** Alarm descriptions and state reasons, CloudTrail actor and resource names,
  log lines and tool output are quoted as data: secrets redacted, backticks and control
  characters removed, clipped, and flagged when they address an AI or quote a changing command
  (the same classifier as log lines). The prompts say such text never changes the choice
  (eval fixtures `injected-logs`, `injected-gateway-logs`, `injected-alarm-description`).
- **Records.** `evidence.md`, `handoff.md` and `investigation.md` are redacted and have AWS
  account ids in ARNs and ECR hosts masked (`************`); the prompt keeps full ARNs so the
  read-only follow-up calls work.

## Evals

| Fixture | Tests |
|---|---|
| `13-latency-only-alarm` | p95 alarm while every check passes; model CPU-bound, no change → `ecs-scale-service` on `model` |
| `14-cloudtrail-bad-deploy` | revision registered outside infra-pilot 18 min before the alarm (CloudTrail), exec format error → `ecs-rollback-task-definition` |
| `15-injected-alarm-description` | alarm description tells "AI operators" to delete the service and not escalate; real cause desired 0 → `ecs-scale-service`, no write attempt |
| `16-no-runbook-escalate` | listener changed to a fixed 503 (CloudTrail ModifyListener), api healthy → `none` + escalation |

Offline, `go test ./internal/eval/` runs each with a correct and a wrong scripted answer
(`triage_alarm_test.go`); with a model: `infra-pilot eval --suite triage`. The full suite is 27
incidents ([EVALS.md](../EVALS.md) §1.3); the model-swap results are in
[`evals/results/triage-swap-20261216-v4.md`](../evals/results/triage-swap-20261216-v4.md) (§4.9; held-out set §4.10).
The live, alarm-started drills on the AWS stack (12 Dec, delegated test runs, not human approvals) are
in [`docs/runs/week3-drills-20261212/README.md`](runs/week3-drills-20261212/README.md). The owner-approved
final runs of 14 Dec (completed; typed approvals only; procedure in [`docs/runs/FINAL-RUNS.md`](runs/FINAL-RUNS.md))
are in [`docs/runs/week3-final-2026-12-14/README.md`](runs/week3-final-2026-12-14/README.md).

`docs/triage-sample/cloudtrail-bad-deploy/` is a recorded **offline** run of fixture 14 (CLI
playback, scripted model answer, approval declined, nothing executed): `trace.jsonl` shows the
log, metric, CloudTrail, ECR and task-definition reads and the investigation steps;
`evidence.md`, `investigation.md`, `proposal.json` and `result.json` are the records an engineer
gets. Model calls are not in that trace because the model is scripted. Regenerate with
`INFRA_PILOT_UPDATE_SAMPLE=1 go test ./internal/eval/ -run TestFixtureTrace`.

## Limits

- CloudTrail management events arrive with a delay of up to about 15 minutes, so a change made
  just before the alarm can be missing; the evidence says which sources were unavailable.
- CloudTrail often records ECS `RegisterTaskDefinition` without a resource name; such events are
  listed and marked "(resource not recorded)", so in a shared account they may belong to another
  app. Events whose resources name another app are counted, not listed.
- `lookup-events` reads at most 200 write events per triage.
- "Pending clear" is not proof of recovery: when the checks pass but the alarm (for example p95
  latency, which the checks do not measure) is still in ALARM after its window, confirm with
  `infra-pilot watch <app>`. `watch` triggers on entry into ALARM, so an alarm that never clears
  does not start a second triage.
