# Triage sample records — SCRIPTED, recorded-fixture run (not a model run)

> **Read this first.** `cloudtrail-bad-deploy/` is a **scripted sample**. The AI's investigation
> steps and its proposal are fixed strings written in the test, not output from a model. No model
> was called, no cloud was contacted, and nothing ran. The whole triage took **9 ms**
> (`trace.jsonl`, `run.end` `duration_ms: 9`), and `result.json` has an empty `llm_call`
> (`provider: ""`, `input_tokens: 0`). Do not read the root cause, confidence or runbook choice in
> `proposal.json` as evidence of model quality.

## What it is

| Item | Value |
|---|---|
| Generator | `internal/eval/triage_alarm_test.go` `TestFixtureTraceShowsLogsMetricsAndChanges` |
| Incident | eval fixture 14, `cloudtrail-bad-deploy` (a task definition registered outside infra-pilot runs an image that fails with `exec format error`) |
| Cloud | none: every `aws` command is answered by CLI playback from the fixture (`cliPlayback`) |
| Model | none: `scriptLLM` returns the fixed investigation steps and the fixed proposal from the test source |
| Approval | declined by the test (`sample: declined (offline fixture run, nothing is executed)`), so no runbook step ran |
| Recorded | 11 Dec 2026, 7:19 PM UTC (timestamps in UTC) |
| Regenerate | `INFRA_PILOT_UPDATE_SAMPLE=1 go test ./internal/eval/ -run TestFixtureTrace` |

## Why it is scripted

The sample exists to show **what the records look like** and **what the triage reads**, not how
well a model answers:

- `trace.jsonl` and `actions.log` show the read-only calls the triage makes: logs, metrics,
  CloudTrail, ECR and task definitions, plus the investigation tool steps.
- `evidence.md`, `investigation.md`, `proposal.json` and `result.json` are the files an engineer
  gets after a triage.
- Redaction is applied: the test plants `DB_PASSWORD=hunter2` and an access key ID in the logs and
  checks that no record contains them.

A scripted model keeps the sample deterministic and repeatable with no model access, no cost and
no cloud. Anyone can regenerate the same records offline. Model calls are not in this trace
because no model ran.

Model quality is measured elsewhere, with real model calls on the same fixtures:
[`EVALS.md`](../../EVALS.md) and the model-swap results in
[`evals/results/`](../../evals/results/). The live, alarm-started runs on AWS are under
[`docs/runs/`](../runs/).

## Account IDs

- `111122223333` (the `--registry-id` of the `ecr describe-images` call in `actions.log` and
  `trace.jsonl`) is **AWS's own documentation example account ID**. It comes from the synthetic
  fixture. It is not a real account, and it is the only account ID left unmasked in the sample.
- Every account ID inside an ARN or an ECR host name is masked as `************` by the triage
  record masker (`MaskAccountIDs`, `internal/triage/alert.go`), the same way as in live records.
  The bare `--registry-id` argument is neither, so it stays as the fixture wrote it. It is left as is so that a regenerated sample stays
  byte-identical to the committed one.
