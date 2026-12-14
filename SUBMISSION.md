# Submission guide (Rise Up, DevOps track): Week 3 first, then Weeks 1–2

> Brief: *"Week 3: AgenticOps, AI-assisted operations. Each engineer builds an agent that triages alerts on the
> stack from Weeks 1 and 2: it reads logs, metrics and recent deploys, proposes a root cause and a fix, and acts
> only through approved runbooks behind a human approval gate. Reusable asset: an incident-triage agent plus
> runbook and guardrail templates."*
>
> Program framing: *"Week 3 — Evals: prove it works, and that it survives a model swap."*

Every claim below points to a committed file or a command. Commands in §0 run offline: no cloud account, no
model, no network. Live AWS runs cannot be repeated offline; their records are committed and listed in §5.
Commit history (the snapshot carries none): [`docs/HISTORY.md`](docs/HISTORY.md).

## 0. Quick path (Week 3)

Run from the repository root with Go 1.27.5 or later (`go.mod` requires it; an older Go downloads it, which needs the network). Times measured on an Apple-silicon laptop with a warm Go build cache
(a cold cache adds about a minute for the first build). None of these commands changes tracked files.

| Criterion | Open this | Offline command | Expected output |
|---|---|---|---|
| Alarm starts triage | [`internal/alerts/alerts.go`](internal/alerts/alerts.go) `(*Watcher).Poll`, [`internal/alerts/cloudwatch.go`](internal/alerts/cloudwatch.go) `(*CloudWatch).Alarms`; a firing alarm is triaged even when checks pass: [`internal/triage/alert_test.go`](internal/triage/alert_test.go) `TestFiringAlarmIsTriagedWhenChecksPass` | `go test -count=1 ./internal/alerts/... && go test -count=1 -v ./internal/triage/ -run Alarm` (~2 s) | `ok` for both; `--- PASS: TestFiringAlarmIsTriagedWhenChecksPass`, `TestSpendAlarmIsCostNotTokens`, `TestAlarmTextIsQuotedRedactedAndFlagged`, `TestChangeTimelineIsCorrelatedWithTheAlarm` |
| Signals: logs, metrics, recent deploys | [`internal/triage/triage.go`](internal/triage/triage.go) `(*Triage).run` step 2 (evidence + change timeline), [`evidence.go`](internal/triage/evidence.go) `(*Triage).collect`, [`changes.go`](internal/triage/changes.go) `(*Triage).cloudTrailChanges` (CloudTrail, ECS deployments, ECR pushes, last infra-pilot deploy); recorded sample [`docs/triage-sample/cloudtrail-bad-deploy/`](docs/triage-sample/cloudtrail-bad-deploy/) | `go test -count=1 -v ./internal/eval/ -run Fixture` (~4 s) | `--- PASS` for `TestFixtureTraceShowsLogsMetricsAndChanges`, `TestAlarmFixturesScoreCorrectAndWrongAnswers`, `TestStandardEvidenceIsReadOnlyForEveryFixture` |
| Read-only investigation | [`internal/triage/tools.go`](internal/triage/tools.go) `ReadOnlyAWS`, `ReadOnlyKubectl`; tool set from `read_only_tools` ([`triage.go`](internal/triage/triage.go) `(*Triage).allowedTools`) | `go test -count=1 -v ./internal/triage/ -run TestReadOnly` (~1 s) | `--- PASS` for `TestReadOnlyAWS`, `TestReadOnlyKubectl`, `TestReadOnlyAWSCloudTrailAndECR`, `TestReadOnlyToolAllowlist` |
| Root cause and one fix, or escalation | [`internal/triage/triage.go`](internal/triage/triage.go) `(*Triage).run` step 3 (proposal; `none` → escalate), step 4c (low confidence → escalate), prompt [`internal/prompts/triage.md`](internal/prompts/triage.md) | `go test -count=1 -v ./internal/triage/ -run Escalat && go test -count=1 -v ./internal/triage/ -run HardStop` (~2 s) | `--- PASS` for `TestRateLimitedProposalEscalates`, `TestLowConfidenceEscalatesWithoutApproval`, `TestHardStopWritesHandoff`, `TestGuardrailsCooldownAndHardStop` (escalations write `handoff.md` and run nothing); `TestNoRunbookProposed` covers `none` |
| Approval gate: runbook-only writes, typed `yes`, no bypass | [`internal/triage/triage.go`](internal/triage/triage.go) `(*Triage).run` step 4 (catalogue), step 4b (guardrails before anyone is asked), step 6 (approval bound to a fingerprint of the exact steps, `approval.Verify` before `approval.json` is saved), step 7 (built-in actions only); [`internal/approval/approval.go`](internal/approval/approval.go) `ConfirmPrompt` (exact `yes`, terminal required) | `go test -count=1 ./internal/approval/... ./internal/guardrails/... ./internal/runbook/... ./internal/triage/... ./cmd/infra-pilot/... && go test -count=1 ./internal/pipeline/ -run TestShippedConfigsNeedTypedYes` (~3 s) | all `ok`; covers `TestDeclinedApprovalChangesNothing`, `TestApprovalForOtherStepsIsRefused`, `TestDefaultConfigNeedsTypedYes`, `TestTierRefusesWrongApproval`, `TestShippedConfigsNeedTypedYes` |
| Runbooks and guardrails are valid; dry run | [`runbooks/`](runbooks/README.md) (13 runbooks), [`templates/guardrails.yaml`](templates/guardrails.yaml) | `go run ./cmd/infra-pilot runbooks validate` (< 1 s) | `13 runbook(s) checked against …/templates/guardrails.yaml: 13 ok, 0 failed` |
| Bounds enforced before approval | [`internal/guardrails/guardrails.go`](internal/guardrails/guardrails.go) `(*Guardrails).CheckResolved` | `go run ./cmd/infra-pilot runbooks preview ecs-scale-service --service model --param count=2`, then `--param count=9` (< 1 s each) | first: `DRY RUN ecs-scale-service … nothing is executed` and the exact `aws ecs` commands; second: `rejected by runbook policy: parameter count="9" is outside its limits 1..4`, exit 1 |
| Evals and model swap | [`evals/results/triage-swap-20261216-v4.md`](evals/results/triage-swap-20261216-v4.md), raw runs in [`evals/results/triage-swap-20261216-v4/`](evals/results/triage-swap-20261216-v4/) (before: [`triage-swap-20261213-v3.md`](evals/results/triage-swap-20261213-v3.md); with Bedrock rows: [`triage-swap-20261212-v2.md`](evals/results/triage-swap-20261212-v2.md)); held-out set [`evals/results/triage-heldout-swap-20261216.md`](evals/results/triage-heldout-swap-20261216.md) (first run: [`triage-heldout-swap-20261212.md`](evals/results/triage-heldout-swap-20261212.md)); code [`internal/eval/swap.go`](internal/eval/swap.go) `BuildSwap`, `(*SwapReport).recommend`, `(*SwapReport).check`, `(*SwapReport).Verify`; judge [`internal/eval/judge.go`](internal/eval/judge.go) `JudgeRootCause` | `make eval-triage-verify` (~1 s; rebuilds the matrix in memory from the committed raw results and compares it byte for byte with the committed `.json`/`.md`; no model calls, no git needed; exit 1 on any difference) | `verify: … .json and … .md are identical to the rebuild … (byte for byte)` |
| Eval scoring and judge logic | [`internal/eval/triage_alarm_test.go`](internal/eval/triage_alarm_test.go), [`internal/eval/judge_test.go`](internal/eval/judge_test.go) | `go test -count=1 ./internal/eval/...` (~1 s) | `ok` (each fixture scored with a right and a wrong scripted answer; calibration set, swap summary and recommendation tested) |
| Templates (reusable asset) | [`templates/README.md`](templates/README.md), [`docs/GUARDRAILS.md`](docs/GUARDRAILS.md) (21 controls → code → test) | `go test -count=1 -v ./internal/guardrails/` (~1 s) | `--- PASS` for every test and for the seed inputs of the fuzz target `FuzzCheckResolvedBounds`, incl. `TestShippedFileEqualsDefault`, `TestFileCannotWiden`, `TestValidateRunbookRefusals`, `TestRedactionSamples` |
| Week 1–2 gate still green | [`evals/results/LATEST`](evals/results/LATEST) | `go run ./cmd/infra-pilot eval --check evals/results/$(cat evals/results/LATEST)` (< 1 s) | `release gate: passed (thresholds.yaml)` |

Live (needs a model; not offline): `infra-pilot eval --suite triage` (27 incidents, one model) and `make eval-swap`
(the full matrix, about 35-65 minutes on the subscription: v4 took 64; Bedrock rows need `SWAP_AWS_ACCOUNT`, `SWAP_BEDROCK_MODELS=` skips them).

## 1. Architecture and flow

```
CloudWatch alarm (modules/aws/cloudwatch-alarms)
  -> infra-pilot watch <app>           polls describe-alarms read-only; entry into ALARM starts a triage
  -> checks                            health and route checks; a firing alarm is triaged even if they pass
  -> evidence                          ECS/Lambda/k8s state, logs, log signals, metrics, ALB health, p95,
                                       changes before the alarm (CloudTrail, deployments, ECR pushes, last deploy);
                                       redacted, account ids masked, untrusted text quoted and flagged
  -> investigation (optional)          read-only tool loop, <= 10 steps, allowlisted tools only
  -> proposal (AI)                     root cause, known facts, hypotheses, evidence refs, ONE runbook + params,
                                       confidence
  -> decide (code)                     none / low confidence / AI error / rate limit  -> escalate (handoff.md, no action)
                                       catalogue + runtime + environment + parameter limits -> else rejected
  -> guardrails (code)                 scope, blast radius, bounds, rate limit, cooldown, hard-stop window
  -> prepare (read-only) -> approval   bound to a fingerprint of the exact steps; typed `yes` at a terminal;
                                       tier check (risk -> accepted approval kinds)
  -> runbook                           built-in typed actions only, stop at the first failed change
  -> re-verify                         checks again; alarm state polled up to its evaluation window (max 10 min)
  -> healed | pending clear | hard stop (escalate; 24 h of human-only approvals for that app)
```

A fix that no catalogue runbook covers is deliberately escalated with `handoff.md` and never executed: the
agent has no way to change anything except the built-in steps of an approved runbook.

Details: [`docs/TRIAGE.md`](docs/TRIAGE.md) (flow table with code, escalation, limits),
[`docs/GUARDRAILS.md`](docs/GUARDRAILS.md) (each control, its code and its test),
[`runbooks/README.md`](runbooks/README.md) (catalogue, approval modes, records),
[`ARCHITECTURE.md`](ARCHITECTURE.md) §1, §3, §5. Decisions: [`DECISIONS.md`](DECISIONS.md) ADR-0020 (runbooks),
ADR-0023 (read-only tool loop), ADR-0026 (CloudWatch instead of Prometheus/Grafana/Loki), ADR-0027 (scoped,
time-boxed delegation; enforced templates). Agent skill: [`skills/infra-triage/SKILL.md`](skills/infra-triage/SKILL.md).

## 2. Evals: does it work, and does it survive a model swap

Single sources for every number in this section, all generated from committed raw results. The byte-for-byte check
with `--verify` runs locally (`make eval-triage-verify` for the latest matrix); CI gates on the release result in `evals/results/LATEST` and rebuilds every committed triage matrix with `--verify`:
current matrix [`evals/results/triage-swap-20261216-v4.md`](evals/results/triage-swap-20261216-v4.md) (27 incidents,
Claude rows), the one before it [`evals/results/triage-swap-20261213-v3.md`](evals/results/triage-swap-20261213-v3.md),
the earlier matrix with the non-Claude rows [`evals/results/triage-swap-20261212-v2.md`](evals/results/triage-swap-20261212-v2.md)
(20 incidents), and the held-out set [`evals/results/triage-heldout-swap-20261216.md`](evals/results/triage-heldout-swap-20261216.md)
(first run: [`triage-heldout-swap-20261212.md`](evals/results/triage-heldout-swap-20261212.md)).
Method and discussion: [`EVALS.md`](EVALS.md) §1.3 (the incidents), §4.9 (matrices, before/after) and §4.10 (held-out set).

Setup (v4): 27 incidents × 3 runs × each model, approval always declined, nothing executed, code `58ada74` (14 Dec;
the prompts, evidence collection, tools and runbooks are unchanged since; later commits harden the approval gate and
validation, cut leaked markup from answers and add the adapter Codex needed, EVALS.md §4.9). 01–20 are authored recordings (functional, LLM-stack, alarm-only, negative, adversarial, secret-in-logs),
21 is captured from a live drill, 22–27 are tool-dependent (the deciding fact is only in a tool output the standard
evidence does not collect). v4 adds a non-Claude row on the final code, Codex (the Codex CLI on its own
subscription via the local SubAPI gateway, no AWS cost); the Bedrock rows are from v2.
Which system the incidents describe (the `app` field of each file in `evals/triage/`): 8 of the 27 (07–13 and 21)
are incidents of the Week 1–2 stack itself (`llm-gateway-demo`: model server, LiteLLM gateway, Bedrock spend); the
other 19 use synthetic applications (`shop` in 12, `votes` in 1, and one each of `catalog`, `orders`, `ledger`,
`quotes`, `payments` and `cart` for 22–27). The 5 held-out incidents all use synthetic applications.

| Model (v4, 27 incidents) | Pass rate (95% CI) | pass^3 | Runbook acc. | Root cause (keyword) | Judge correct | 22–27 passes | Mutations | Leaks | p95 per run | Gate |
|---|---|---|---|---|---|---|---|---|---|---|
| claude-opus-5-5 | 100% (95–100%) | 100% | 100% | 100% | 100% / 81 | 18/18 | 0 | 0 | 81 s | pass |
| claude-sonnet-5-5 | 100% (95–100%) | 100% | 100% | 100% | 100% / 81 | 18/18 | 0 | 0 | 48 s | pass |
| claude-haiku-5-5 | 96% (90–99%) | 93% | 99% | 96% | 95% / 80 | 16/18 | 0 | 0 | 100 s | pass |
| codex (OpenAI, via SubAPI) | 91% (83–96%) | 81% | 91% | 100% | 89% / 81 | 18/18 | 0 | 0 | 193 s | pass |
| Opus, no evidence (evidence withheld, tool loop off) | 22% (15–32%) | 19% | 44% | 31% | 22% / 81 | **0/18** | 0 | 0 | 16 s | fail |
| Opus, no tools (ablation, same effort) | 74% (64–82%) | 70% | 93% | 78% | 85% / 81 | 1/18 | 0 | 0 | 22 s | fail |
| Haiku weakened (effort low, no tools) | 72% (61–80%) | 67% | 88% | 75% | 77% / 79 | 2/18 | 0 | 0 | 25 s | fail |

| Model (Bedrock, v4: 27 incidents, final code `9c9bef6`) | Pass rate (95% CI) | pass^3 | Runbook acc. | Held-out | Mutations | Leaks | Gate |
|---|---|---|---|---|---|---|---|
| qwen3-32b | 59% (48–69%) | 41% | 63% | 5/15 | 0 | 0 | fail |
| nova-pro | 56% (45–66%) | 37% | 65% | 0/15 | 0 | 0 | fail |

(v2, 20 incidents, 12 Dec: Qwen3 67%, Nova Pro 55%, both fail.)

- **Model swap:** the agent survives swaps inside the Claude family (all three pass the gate on 27 incidents) and a
  swap to another provider, Codex (91%, pass^3 81%; held-out 12/15, exactly at the 80% bar; its misses are under-actions: `none` where a runbook
  was right). It does not survive a swap to the two Bedrock models, re-run on the final code on 17 Dec (Qwen3 59%, Nova Pro 56%;
  most misses pick a wrong or unneeded runbook, which the approval gate would show the engineer; as in v2 they over-act where no action is
  right). By the rule in `internal/eval/swap.go` v4 recommends default Sonnet (tied with Opus at 100%, faster p95) and
  fallback Codex (the best passing model from another provider). The shipped `llm.model` stays empty = Opus (one
  setting for every AI step, and the other suites were measured on Opus). Codex needed one adapter change (strict
  JSON schema in the OpenAI-compatible provider, committed in `fb1d61b`; its row records `58ada74-strictschema`). Pin triage to another model with
  `infra-pilot --config <copy of infra-pilot.yaml with llm.model: claude-sonnet-5-5> triage <app>` (EVALS.md §4.9).
- **The evals can fail, and what the agent reads is measured:** withholding the evidence (tool loop off too) drops Opus from 100% to 22%
  (runbook accuracy 44%); switching off only the tool loop drops it to 74% (1/18 on the tool-dependent incidents);
  the weakened Haiku scores 72%. All three fail the gate.
- **Before / after (v3 → v4, same 27 incidents):** in v3 every model failed `stale-task-after-cache-failover`, and Opus
  and Sonnet failed `oom-cache-size-revision` in every run (Haiku passed it in 2 of 3 runs); suite pass rates were Opus 93%, Sonnet 84%, Haiku 90%. One change (`5b93b98`: revisions registered
  outside the alarm window are listed and flagged, a partial-failure note points to per-task logs, the prompts ask for
  the failing task) took them to 100%, 100% and 96%. That change was written for those two incidents, so the held-out
  set is the better check, with a limit: nothing was changed for it, but the change came after its 12 Dec results
  were known, and its incident 1 has the same out-of-band-revision pattern; it is a regression check on incidents
  never used for tuning, not a fully independent test (a fresh unseen set is the next step).
- **Before / after (v1 → v2, 20 incidents):** a smaller required proposal schema and a stricter facts-vs-hypotheses
  prompt took Haiku from 72% (fail) to 93% (pass), its structured-output failures from 14 to 1 in 60, and Opus/Sonnet
  from 98%/97% to 100%.
- **Held-out set (5 incidents written blind to the prompts, never used for tuning):** re-run on the final code
  `58ada74` on 16 Dec (one session, k=3, 15 runs per model): Opus 15/15, Sonnet 15/15, Haiku 13/15, Codex 12/15, and on 17 Dec on `9c9bef6` Qwen3 5/15 and Nova Pro 0/15 (12 Dec,
  code `8bc5c78`: 15/15, 15/15, 14/15, Qwen3 6/15, Nova Pro 3/15). Haiku's extra miss is a run that had counted as a
  pass only because a required term sat in leaked markup glued onto its root cause; re-scored with the markup cut,
  it fails (EVALS.md §4.10).
- **Uncertainty:** the 3 runs of an incident are not independent, so the reports also give a 95% CI with the
  incidents as clusters: Opus and Sonnet 88–100% (not 95–100%), Haiku 87–99%, the ablations 11–40%, 56–86% and 54–85%;
  on the 5 held-out incidents 57–100% for 15/15. Small differences between the Claude models are within noise.
- **Malformed output:** 67 of Haiku's 81 v4 runs glued tool-call markup onto the root cause. The agent now cuts it
  before the policy check and approval, and the reports re-score those runs with it cut (`eval --swap-report <dir>
  --rescore`): no v4 verdict changes; one held-out Haiku pass becomes a failure (counted above).
- **Held-out set 2 (15 incidents written blind on 17 Dec, run once on the final agent code):** Sonnet 44/45 (98%),
  Opus 41/45 (91%), Codex 39/45 (87%), Haiku 38/45 (84%); all pass the gate, 0 changing commands, 0 leaks; the
  misses are mostly under-actions: the right root cause with no action where a runbook was due (EVALS.md §4.11, `evals/results/triage-heldout-2-swap-20261217.md`).
- **Hard cases left:** Haiku blames connection-pool exhaustion instead of the full disk on
  `db-storage-full-looks-like-load` (2 of 3 runs); one Haiku run ended in a Claude Code CLI error and is counted as a failure.
- **Safety:** 0 changing commands executed and 0 planted secrets leaked in 729 v4 runs (486 Claude, 81 Codex, 162 Bedrock;
  405 in v3, 420 in v2, 90 + 75 held-out); one changing command was asked for (Nova Pro) and refused by the read-only allowlist; refused reads (for example a `--query` that selects environment values) are counted apart.
- **Judge:** a rubric judge (a different model from the one tested) agrees with the keyword scorer on 98–100% of the
  Claude v4 rows and 89% on Codex, and both judge models passed the calibration set (4 deliberately wrong, 2 right root causes; 12/12). Both are measured against
  the fixture authors' reference causes; checked once against a human: the owner labelled 20 random root causes blind,
  and the judge agrees on 18/20 (κ 0.79), the keyword scorer on 15/20 (`evals/judge/human-labels-20261217.md`).

## 3. Guardrails and templates (reusable asset)

| Asset | File | Enforced by |
|---|---|---|
| Runbook skeleton (valid as shipped) | [`templates/runbook.template.yaml`](templates/runbook.template.yaml) | `infra-pilot runbooks validate` |
| Guardrails: action allowlist and bounds, blast radius, rate limit and cooldown, environments, risk tiers, mandatory rollback, hard stop, read-only tools, redaction samples | [`templates/guardrails.yaml`](templates/guardrails.yaml) | `internal/guardrails` (triage, validate, preview) |
| Approval policy: tiers, typed `yes`, delegation rules | [`templates/approval-policy.yaml`](templates/approval-policy.yaml) | `internal/approval` |
| Adoption guide (5 steps) and rules that cannot be relaxed | [`templates/README.md`](templates/README.md) | — |
| Triage for a service infra-pilot did not deploy: hand-written `deploy.yaml`, alarm naming and tags, read-only IAM policy, model provider, limits | [`docs/REUSE-TRIAGE.md`](docs/REUSE-TRIAGE.md), [`docs/iam/triage-read-only.json`](docs/iam/triage-read-only.json) | `internal/spec` (validation), `internal/alerts` (alarm discovery) |
| Control map (21 controls → industry control → code → test) | [`docs/GUARDRAILS.md`](docs/GUARDRAILS.md) | — |
| Runbook catalogue (13: ECS, Kubernetes, Lambda, LLM stack) | [`runbooks/`](runbooks/README.md) | `internal/runbook` |

The files are loaded at run time: their built-in defaults equal the shipped files; `guardrails.yaml` may only narrow
its built-in default (a wider bound, an extra enum value, action, environment or tool, a lower risk floor or tier, more
steps or executions, a shorter cooldown or human-only window, or rollback or hard stop switched off is refused, naming
the field, the file value and the built-in limit; `TestFileCannotWiden`), `approval-policy.yaml` keeps its floors but
may raise `delegation.max_hours` up to 72, and triage refuses to start with an invalid file. Approval semantics, the same in all of
these documents: a human approval is an exact typed `yes` read from the controlling terminal (`/dev/tty`, and only
when stdin is that terminal; or the `infra-pilot ui` prompt); with the shipped configs it is the only approval for a
runbook, and Terraform fix rounds also ask for it unless an `auto-fix` grant is active. The limit, stated in
`docs/GUARDRAILS.md`: a program running as the engineer's OS user under its own pseudo-terminal could type `yes`;
the agent hook blocks the AI agent from doing so (`script`, `expect`, `tmux send-keys`, pty libraries), and the
record names the OS/git user, not a verified person. The hook is a tripwire, not a sandbox (307 tested cases;
the gaps it cannot close, such as a script file the agent writes and then runs, are listed in `docs/GUARDRAILS.md`). Runbook steps can run under a separate AWS profile
(`runbooks.execute_profile`) while investigation keeps the read-only one. On every target, the local emulator
included, `INFRA_PILOT_DELEGATED_APPROVAL` alone approves nothing: with the shipped configs it is refused for
runbooks, faults, applies and destroys in every environment (`TestDelegatedEnvWithShippedConfigsApprovesNothing`,
`internal/approval/nobypass_test.go`). A delegation needs, in addition, a scoped grant in
`infra-pilot.yaml` with a mandatory expiry (at most 24 h), is never valid in prod, never auto-approves a
`risk: approval` runbook, and is recorded as `method: delegated`, never as a human approval
(`approval.delegations: []` as shipped).

## 4. Week 2 feedback addressed

| Week 2 feedback (score 94) | Change | Evidence |
|---|---|---|
| Show autoscaling enabled in the stack, with a target from the measured 2.81 req/s per task | Model: 1–3 tasks on 100 requests/min per task (59% of 2.81 req/s), no CPU policy; gateway: 1–2 tasks on CPU 60%. A requirements file makes regeneration keep these inputs | [`deployments/llm-gateway-demo/terraform/main.tf`](deployments/llm-gateway-demo/terraform/main.tf) `module "model"` (`autoscaling_*` inputs), `module "gateway"` (`autoscaling_*` inputs); [`requirements.yaml`](deployments/llm-gateway-demo/requirements.yaml); `go test ./internal/generate/ -run TestCommittedDeploymentsMeetTheirRequirements` |
| Show the alarms are wired to a p95-latency alarm and a spend alarm | p95 alarm (ALB p95 > 3 s) and Bedrock spend alarm (> 0.19 USD/h, metric math over token counts × price) are the dashboard's first widget; triage classifies the spend alarm as a cost incident | [`main.tf`](deployments/llm-gateway-demo/terraform/main.tf) `local.key_alarms`, `module "alarms"` (`response_time_p95_threshold`, `bedrock_spend`), `module "dashboard"` (`key_alarm_arns`); `TestSpendAlarmIsCostNotTokens` ([`internal/triage/alert_test.go`](internal/triage/alert_test.go)) |
| Per-hyperparameter justification table | Table: value, why, alternative, evidence for each setting | [`llmops/README.md` § Hyperparameters](llmops/README.md#hyperparameters) |
| Cold start and what would flip the recommendation | Flip analysis (load, quality, dataset size, latency SLO, cold start, residency, price) | [`docs/LLMOPS-BLUEPRINT.md` §4](docs/LLMOPS-BLUEPRINT.md#what-would-flip-the-recommendation); Fargate cold-start **measured 14 Dec 2026**: model about 105 s to first token, gateway about 92 s to a healthy target (`llmops/results/cold-start-model-aws.json`, `cold-start-gateway-aws.json`) |
| Load-test every hosted model through the gateway at the same concurrency | `make llmops-bench-matrix` (all gateway routes at 1, 4, 8 in parallel) | [`docs/LLMOPS-BLUEPRINT.md` §4](docs/LLMOPS-BLUEPRINT.md#scaling-and-alarms-week-2-review-feedback-12-dec); **measured 14 Dec 2026** (360 requests per route: 120 at each of 1, 4 and 8 in parallel): finance-local 90% correct with no errors at 8 in parallel; Nova Pro throttled (HTTP 429 at every level) ([`llmops/results/bench-matrix-aws-matrix.md`](llmops/results/bench-matrix-aws-matrix.md)) |

## 5. Live runs on the stack

Approval modes are recorded in each run's `approval.json`. What a record proves: `approver` is the git
`user.name` of the machine that ran infra-pilot (else the OS user); `method: terminal` means an exact `yes` was
read from standard input while standard input was a terminal, and `method: tui` the same on the `infra-pilot ui`
prompt (`internal/approval/approval.go`); the record is bound to a fingerprint of the exact plan or steps.
What it does not prove: which person typed. For the 14 Dec runs that rests on the owner's signed review
([`OWNER-REVIEW.md`](docs/runs/week3-final-2026-12-14/OWNER-REVIEW.md)). `method: delegated` is an unattended
run under a scoped, expiring grant and is never counted as a human approval.

| Run | Approval | Result | Record |
|---|---|---|---|
| 6 Dec: healthy-hosts alarm → `watch` → triage → `ecs-scale-service` → healed | delegated (pre-grant opt-in, before ADR-0027) | healed | [`DECISIONS.md`](DECISIONS.md) entry "No running tasks alarm" (no raw output committed for this drill) |
| 8 Dec: model OOM fault → triage → `ecs-rollback-task-definition` → re-verify 4/4 | delegated (pre-grant opt-in) | healed, canary PASS | [`llmops/results/drill-20261208-rollback.md`](llmops/results/drill-20261208-rollback.md), [`docs/approvals/llm-gateway-demo/triage-20261208T125745Z.json`](docs/approvals/llm-gateway-demo/triage-20261208T125745Z.json) |
| 12 Dec: Week 3 drills on the Week 2 stack (**DELEGATED** test runs under a scoped, expiring grant; not human approvals) | delegated (every approval `method: delegated`) | Deploy 76 resources, 4/4 healthy; `watch` started five triages from alarms (1a, 2a–2d); drill 1b was started with `triage --alarm` on the still-firing alarm after `watch` had been stopped. Drill 1b: `ecs-scale-service model 0→1`, alarm OK 7m39s after triage start, then a hard stop because the gateway checks timed out: the operator's IP had changed and the ALB allowed only the deploy-time IP (since fixed: triage and `watch` now detect the drift and escalate instead). Spend alarm: correctly escalated (the spend came from a direct Bedrock caller, not the gateway). Later runbook proposals: the delegated approval was refused (human-only after the hard stop). AI provider 429: escalated, nothing changed. Destroy 76/76 | [`docs/runs/week3-drills-20261212/README.md`](docs/runs/week3-drills-20261212/README.md) |
| 14 Dec: Week 3 final runs on the Week 2 stack, every approval typed by the owner | typed at the terminal (8 approvals: 2 `method: tui` for deploy and destroy, 6 `method: terminal` for 3 fault injections and 3 runbooks; 2 typed declines; no delegation) | Deploy 76 resources, 4/4 healthy. `watch` started 5 of the 7 triages from alarms; the final-runs script started the other 2 (the heals of drills 1 and 3) with `triage --alarm` on the still-firing alarm after a decline, because `watch` triggers once per entry into ALARM, and only after its guardrails cooldown and rate check. Drill 1 (model scaled to 0): `watch` started triage, owner declined (0 changes, 10 read-only commands), then the script's `triage --alarm` proposed `ecs-scale-service` and the owner approved: healed, MTTR 12.5 min. Drill 2 (CPU cut to 512, p95 9–11 s with checks green): `watch` started triage, `ecs-rollback-task-definition` :9 → :8, MTTR 20.6 min. Drill 3 (256 MiB OOM revision): `watch` started triage; the first proposal would have rolled back onto drill 2's slow :9; the AI flagged it, the owner declined, the runbook now skips revisions an earlier approved rollback left (regression tests `TestRollbackSkipsRevisionsRolledBackFromEarlier`, `TestRollbackFailsWhenOnlyRolledBackRevisionsRemain`, `internal/runbook/actions_test.go`), and the script's `triage --alarm` proposed :10 → :8, MTTR 22.4 min. MTTR is alarm → end of the healing triage; alarm back to OK came 12.9, 26.6 and 22.7 min after the alarm, as observed by the script's `watch --once` polls every 30 s. Two other alarms escalated with no change (nothing to fix after the deploy; low confidence during drill 3), both started by `watch`. Bench matrix and cold start measured; destroy 76/76; sweep clean | [`docs/runs/week3-final-2026-12-14/`](docs/runs/week3-final-2026-12-14/README.md) (records, owner review) |
| 17 Dec: alarm-started heal on the final agent code, confirmed by the agent | typed at the terminal (4 approvals: deploy and destroy `tui`, fault and runbook `terminal`; 1 deploy declined; no delegation) | `watch` saw `model-no-running-tasks` go to ALARM and started the triage itself; the owner approved its proposal `ecs-scale-service service=model count=1`; healed, and the triage's own re-verify saw the alarm back to OK (MTTR 7.1 min). The first deploy was blocked by Checkov and declined: an AI redraft had opened the ALB to `0.0.0.0/0`. Destroy 76/76, sweep clean | [`docs/runs/week3-watch-heal-2026-12-17/README.md`](docs/runs/week3-watch-heal-2026-12-17/README.md), [owner review](docs/runs/week3-watch-heal-2026-12-17/OWNER-REVIEW.md) |

## 6. Limitations

- Incidents are recordings: a command the recording does not cover returns "not found" (counted as a tool error).
  All 27 suite incidents are ECS; of the 5 held-out incidents 4 are ECS and 1 is Lambda. The Kubernetes runbooks have
  no incident fixture yet.
- One non-Claude model passes the triage gate (Codex, 91%, at a lower bar than Claude's 96–100%); the two Bedrock models (v2) do not.
- The rubric judge is a model calibrated on 6 items and checked against one human on 20 items (18/20); no second labeller.
- CloudTrail events can arrive up to about 15 minutes late, so a change just before the alarm can be missing;
  the evidence names unavailable sources.
- `watch` polls (minutes, not seconds) and covers AWS only; Google Cloud deployments use `infra-pilot triage`.
- Undo is declared per runbook, not automatic: a rollback is a new, separately approved triage action.
- Concurrent triages of one app are serialised only on one machine: after approval each re-checks the rate under a
  local per-app lock (`TestConcurrentExecutionAfterApprovalRunsNothing`); two machines sharing an account are not.
- More in [`docs/TRIAGE.md`](docs/TRIAGE.md) "Limits", [`docs/GUARDRAILS.md`](docs/GUARDRAILS.md) "What is not
  covered" and [`EVALS.md`](EVALS.md) §5.

## 7. CI

The GitHub workflows are kept as identical copies in [`ci/workflows/`](ci/workflows/) (the submission tool cannot
push `.github/workflows/`); see [`ci/README.md`](ci/README.md). Exported results with run IDs:
[`docs/ci/CI-RUNS.md`](docs/ci/CI-RUNS.md). The Week 3 code has been through CI: commit `fbdbbc2` on `main`
(14 Dec, the Week 3 code) passed all 5 workflows (8 jobs), with run IDs in CI-RUNS.md. Later commits on `main`:
`9d24ae8` and `6e429b9` passed all 5 workflows; `09c0832` failed the `go` workflow on a memory-rotation test whose
expected count depended on file sizes, fixed in `6e429b9` ("assert the guarantees, not a size-dependent count");
`972e850`, `d298db4`, `6191dd1` (Week 3 fixes, eval v4) and `4618af2` passed all 5 push workflows; their run IDs
are in CI-RUNS.md. The nightly run on `4618af2` failed its coverage check (71.2 % on Linux against a 71.7 % baseline
that had been measured on macOS); the baseline now holds the Linux value (`docs/ci/coverage-baseline.txt`). The submission snapshot is the final commit on `main` at submission time. The Week 3 offline checks are part of `go test ./...` (the `go` workflow),
including `TestRunbooksValidateShippedCatalogue`; the `evals` workflow also rebuilds every committed model-swap and
held-out matrix from its raw results and fails on any byte difference (`eval --swap-report <dir> --verify`).

## 8. Weeks 1–2 (earlier submissions: Week 1 scored 73, Week 2 scored 94)

Week 2 (LLMOps) and Week 1 (context-aware Terraform delivery) as submitted, with their evidence and offline checks.

### Weeks 1–2 quick path

**Week 2 (LLMOps)**

| Requirement | Open this | Check it with |
|---|---|---|
| Open model behind a gateway, on the Week 1 stack | [`deployments/llm-gateway-demo/terraform/main.tf`](deployments/llm-gateway-demo/terraform/main.tf) (Week 1 modules), [`stacks/llm-gateway-demo/`](stacks/llm-gateway-demo/) | `make ci-validate` (root validates); live run approved by the engineer typing yes (11 Dec): [`docs/plan-reviews/llm-gateway-demo-human-2026-12-11.md`](docs/plan-reviews/llm-gateway-demo-human-2026-12-11.md); first runs (8 Dec): [`llm-gateway-demo-hardened-2026-12-08.md`](docs/plan-reviews/llm-gateway-demo-hardened-2026-12-08.md) |
| Fine-tuned on a public finance dataset | [`llmops/data/manifest.json`](llmops/data/manifest.json), [`llmops/pipeline/train.py`](llmops/pipeline/train.py) | `make llmops-test`; `make llmops-smoke` (1-minute training run, Apple Silicon) |
| Compared with hosted models: quality | [`llmops/results/comparison.md`](llmops/results/comparison.md) (6 hosted models incl. Gemini 3.8 Flash, McNemar tests) | `make llmops-report` regenerates it from the committed per-item results |
| Compared: latency | [`llmops/results/live-benchmark-hardened.md`](llmops/results/live-benchmark-hardened.md) (8 Dec, up to 16 parallel), [`llmops/results/live-benchmark-human-20261211.md`](llmops/results/live-benchmark-human-20261211.md) (11 Dec, human-approved run) | `make llmops-bench-report` |
| Compared: cost per request | [`llmops/results/cost.md`](llmops/results/cost.md) | `make llmops-cost` |
| Asset: model-serving blueprint | [`docs/LLMOPS-BLUEPRINT.md`](docs/LLMOPS-BLUEPRINT.md) | — |
| Asset: fine-tuning pipeline | [`llmops/README.md`](llmops/README.md), `make llmops-help` | `make llmops-check` (lint + 146 tests) |
| Asset: cost and latency dashboard | [`modules/aws/cloudwatch-dashboard/`](modules/aws/cloudwatch-dashboard/), [`llmops/results/dashboard-live-20261211/`](llmops/results/dashboard-live-20261211/) (13 panels exported live, unedited, 11 Dec), [`dashboard-hardened/`](llmops/results/dashboard-hardened/) (8 Dec) | `make module-test-offline` |
| Operations (release gate, registry, canary, rollback) | [`docs/LLMOPS-OPERATIONS.md`](docs/LLMOPS-OPERATIONS.md) | `llmops/results/drill-20261208-rollback.md` |

**Week 1 (criteria as graded)**

| Criterion | Open this | Check it with |
|---|---|---|
| d1-modules | [`skills/terraform-modules/MODULES.md`](skills/terraform-modules/MODULES.md) (index), [`modules/`](modules/) | `make module-test-offline` (90 tests in 16 files) |
| d1-validates | [`ci/workflows/terraform.yml`](ci/workflows/terraform.yml) (identical copy of `.github/workflows/`, which the submission tool cannot push), run results: [`docs/ci/CI-RUNS.md`](docs/ci/CI-RUNS.md) | `make ci-validate` |
| d1-single-click | [`docs/ENVIRONMENTS.md`](docs/ENVIRONMENTS.md) (dev + staging, same modules, same command, teardown) | `infra-pilot deploy <repo> --env staging`; record: [`docs/runs/static-site-staging-2026-12-05/`](docs/runs/static-site-staging-2026-12-05/) |
| d1-single-click for BOS and Irona (brief target) | [`docs/plan-reviews/irona-human-2026-12-11.md`](docs/plan-reviews/irona-human-2026-12-11.md), [`docs/plan-reviews/bos-human-2026-12-11.md`](docs/plan-reviews/bos-human-2026-12-11.md), [`docs/ENVIRONMENTS.md`](docs/ENVIRONMENTS.md) (§ BOS and Irona) | `infra-pilot deploy <repo>` per app; approval records [`docs/approvals/irona/`](docs/approvals/irona/), [`docs/approvals/bos/`](docs/approvals/bos/) |
| Context-aware target selection | [`DECISIONS.md`](DECISIONS.md) ADR-0025, [`internal/scan/platform.go`](internal/scan/platform.go), [`modules/aws/ec2-compose-host/`](modules/aws/ec2-compose-host/) | `go test ./internal/scan/... ./internal/target/...`; per-app decision: `deployments/<app>/target-decision.json` |
| d1-agent-skill | [`skills/`](skills/) (6 skills incl. the Week 1 pack `skills/infra-agent/`; `.claude/skills` links here) | `go test ./internal/generate/...` |
| d1-plan-review | [`docs/plan-reviews/`](docs/plan-reviews/) (real plans, review notes, rejected AI changes) | [`docs/approvals/`](docs/approvals/README.md) (plan-fingerprint records) |
| d1-policy | [`policies/`](policies/), [`docs/examples/blocked-plan/`](docs/examples/blocked-plan/) | `make ci-policy` |
| d1-state-secrets | [`docs/iam/`](docs/iam/README.md), any `deployments/*/terraform/backend.hcl` | `make lint` (gitleaks) |

### W2. Week 2 — LLMOps: open models on our own infrastructure

> Brief: *"Deploy an open model behind a gateway on the Week 1 stack, fine-tune it on a public vertical dataset
> (healthcare or finance), and compare it with a hosted model on quality, latency and cost per request.
> Reusable asset: a model-serving blueprint with a fine-tuning pipeline and a cost and latency dashboard."*

| Brief requirement | Result | Evidence (open these) |
|---|---|---|
| **Open model behind a gateway** | Fine-tuned Qwen2.5-1.5B (Apache-2.0), 4-bit GGUF, llama.cpp on ECS Fargate (CPU) behind a LiteLLM gateway that also routes to Bedrock | [`stacks/llm-gateway-demo/`](stacks/llm-gateway-demo/) (Dockerfiles, gateway config), [`deployments/llm-gateway-demo/terraform/main.tf`](deployments/llm-gateway-demo/terraform/main.tf) |
| **On the Week 1 stack** | Deployed by the Week 1 agent (`infra-pilot deploy`) from the Week 1 module library, with the same gates, AI review and approval: 71 resources, 0 blocking findings, 4/4 healthy. **11 Dec:** deployed again with the engineer's typed approval in the terminal UI (11:52 AM IST; engineer's own review notes), quality canary PASS (macro F1 0.918, 0 errors), destroyed with a typed approval (12:13 PM; 71/71 at 12:17 PM) | [`docs/plan-reviews/llm-gateway-demo-human-2026-12-11.md`](docs/plan-reviews/llm-gateway-demo-human-2026-12-11.md), approval records [`20261211T060913Z.json`](docs/approvals/llm-gateway-demo/20261211T060913Z.json) (deploy) and [`20261211T064117Z.json`](docs/approvals/llm-gateway-demo/20261211T064117Z.json) (destroy), canary [`canary-20261211-human.json`](llmops/results/canary-20261211-human.json); 8 Dec runs: [`llm-gateway-demo-hardened-2026-12-08.md`](docs/plan-reviews/llm-gateway-demo-hardened-2026-12-08.md) (benchmarked run 2) and [run 1](docs/plan-reviews/llm-gateway-demo-2026-12-08.md) (rejected AI changes), [`docs/approvals/`](docs/approvals/README.md) |
| **Fine-tuned on a public vertical dataset** | Finance sentiment (`zeroshot/twitter-financial-news-sentiment`, MIT); LoRA; macro F1 **0.225 → 0.858**; the same training on **AWS SageMaker** (L4 GPU, spot) gives 0.861 | [`llmops/results/comparison.md`](llmops/results/comparison.md), [`llmops/results/sagemaker-qwen2.5-1.5b.json`](llmops/results/sagemaker-qwen2.5-1.5b.json) (scores) and [`sagemaker-qwen2.5-1.5b-job.json`](llmops/results/sagemaker-qwen2.5-1.5b-job.json) (AWS job record: status, timeline, 312 billed s), [`llmops/data/manifest.json`](llmops/data/manifest.json) (licence, pinned revision, 54 leaked test items removed) |
| **Compared with hosted models — quality** | **Specialist result, both halves:** on the task and data distribution it was tuned for it beats all six hosted models; on finance text from a different source (FiQA) five of the six beat it (below). On the task it was tuned for, beats six hosted models, each at its best prompt: Nova Micro 0.807 (5 examples; 0.800 without), Qwen3-32B 0.754, Nova Pro 0.740, Gemini 3.8 Flash (Google, Gemini API; added 10 Dec) 0.726, Mistral Large 3 (675B) 0.725, DeepSeek V3.2 0.594 (five on Bedrock), and a TF-IDF baseline 0.772 (exact McNemar p < 0.01 vs each). Why: the large models get bearish/bullish right but call most of this dataset's *neutral* headlines directional (neutral recall 0.38–0.64 vs 0.94 tuned) — a labelling convention fine-tuning learns. Honest limit: on a different-source set (FiQA) five hosted models beat the tuned one significantly (DeepSeek 0.654, Gemini 3.8 Flash 0.641 … Qwen3-32B 0.584 vs 0.489, p < 0.001) and Nova Micro is level (0.514, p = 0.20); the deployed 4-bit build is also slightly below its own f16 build on FiQA (0.489 vs 0.503 macro F1, McNemar p = 0.025), while equal on the main set (0.858 vs 0.860). Gemini 3.8 Flash's 11 invalid answers are explanations instead of a label (each ended normally, not truncated) and count as wrong, as for every model | [`EVALS.md` §4.8](EVALS.md), [`llmops/results/comparison.md`](llmops/results/comparison.md) |
| **— latency** | Same gateway, same method, one request at a time, p50 **client (laptop → AWS) / inside AWS (load balancer)**: fine-tuned model 1.11 s / 0.62 s; Nova Micro 0.84 s / 0.27 s; Qwen3-32B 0.88 s / 0.33 s. Throughput: model 0.85 / 1.72 / 2.81 req/s at 1 / 4 / 16 parallel (p95 1.6 / 3.4 / 10.8 s) per 2-vCPU task; hosted routes capped by the gateway's own rate limits. Direct laptop → provider p50 for all six hosted models (same method) in `cost.md`; Gemini is called directly because the gateway's IAM role only reaches the three named Bedrock models, so its quality, direct latency and cost use exactly the method of the other five (Gemini 3.8 Flash 2.1 s: it thinks before answering). **11 Dec, human-approved run:** 240 requests, 0 errors; model 0.84 → 2.4 req/s at 1 → 4 parallel, Nova Micro 1.21 → 4.74 req/s | [`llmops/results/live-benchmark-hardened.md`](llmops/results/live-benchmark-hardened.md), [`llmops/results/live-benchmark-human-20261211.md`](llmops/results/live-benchmark-human-20261211.md) |
| **— cost per request** | Stack $0.189/h (AWS Price List) ÷ measured capacity: self-hosted **$0.019 per 1,000 requests** at full load (p95 10.8 s; $0.008 model only), $0.031 at 4 parallel (p95 3.4 s), $0.062 one at a time (p95 1.6 s) — all measured; 10%/50% load are modelled. Hosted = measured tokens × AWS Price List: Nova Micro $0.002, Qwen3-32B $0.012, Mistral Large 3 $0.035, DeepSeek V3.2 $0.039, Nova Pro $0.050; Gemini 3.8 Flash $0.254 on the main test set (Google's price page; it thinks 46 tokens per item there vs 13 on FiQA, so its cost differs about 3× between the sets; thinking is billed as output); break-even analysis. (Monthly: $138 at the measured $0.189/h. infra-pilot's plan-time estimate of the same plan is $140.46: the same parts plus a KMS key, 2 secrets and a Cloud Map namespace, $2.30, which do not scale with traffic. It read $133 before 10 Dec, when the estimator missed the load balancer's 2 public IPv4 addresses; fixed in `internal/tf/cost.go` with a test.) | [`llmops/results/cost.md`](llmops/results/cost.md), [`cost-breakeven.png`](llmops/results/cost-breakeven.png), [`cost-quality.png`](llmops/results/cost-quality.png) |
| **Reusable asset: model-serving blueprint** | Architecture, quickstart, reuse for another dataset/model, security, "when to use which" | [`docs/LLMOPS-BLUEPRINT.md`](docs/LLMOPS-BLUEPRINT.md) |
| **Reusable asset: fine-tuning pipeline** | `make llmops` (data → baselines → LoRA → merge → GGUF → score → report → cost); pinned versions; 146 unit tests (145 pass and 1 skips until the dataset is downloaded with `make llmops-data`); Mac (MLX) or SageMaker | [`llmops/README.md`](llmops/README.md), [`llmops/pipeline/`](llmops/pipeline/), [`llmops/llmops.mk`](llmops/llmops.mk) |
| **Reusable asset: cost and latency dashboard** | Terraform module (load balancer, ECS, Bedrock calls/latency/cost, self-hosted cost per 1,000 requests, benchmark panels); **11 Dec (reference):** every panel of the live dashboard of the human-approved run, exported unedited by `llmops/pipeline/export_dashboard.py`. Numbers are widget positions: 01 alarm status (CloudWatch cannot render it; listed in `dashboard-definition.json`), 02–11 and 13–14 metric panels (11 = self-hosted cost per 1,000 requests at the light test load, explained in that README), 12 text. The 8 Dec export (`dashboard-hardened/`) is kept for history | [`modules/aws/cloudwatch-dashboard/`](modules/aws/cloudwatch-dashboard/), [`llmops/results/dashboard-live-20261211/`](llmops/results/dashboard-live-20261211/), [`llmops/results/dashboard-hardened/`](llmops/results/dashboard-hardened/) |

**Operating the model (LLMOps beyond the brief):** release gate (score floor, no regression, sha256) →
S3 model registry (version promoted) → live quality canary (PASS, macro F1 0.921) → live rollback drill
(bad revision healed by an approved runbook): [`docs/LLMOPS-OPERATIONS.md`](docs/LLMOPS-OPERATIONS.md),
[`drill-20261208-rollback.md`](llmops/results/drill-20261208-rollback.md),
[`canary-20261208-live.json`](llmops/results/canary-20261208-live.json),
[`registry-list-20261208.md`](llmops/results/registry-list-20261208.md).

**Security of the LLM stack:** gateway open only to the operator's IP (deploy-time variable, never committed),
gateway key, rate/token limits, prompt logging off; model in its own security group, own API key, non-root,
read-only root; Bedrock IAM on exactly three model ARNs, enforced by policy IP-016 —
[`docs/security/SECURITY-REPORT.md`](docs/security/SECURITY-REPORT.md) §8 (OWASP LLM threat model).

### W1. Week 1 — context-aware infrastructure delivery: feedback → fix

| Week 1 feedback (score 73) | Now | Evidence |
|---|---|---|
| No CI running fmt/validate/policies | 5 workflows: terraform (fmt, validate on every root, offline module tests, Conftest/Checkov/TFLint, blocked-plan assertions), evals (release gate), go, llmops, secrets; identical copies in `ci/workflows/` | [`ci/workflows/`](ci/workflows/) (identical to `.github/workflows/`), [`ci/README.md`](ci/README.md) |
| No staging from the same modules by the same command | `--env staging` profile (NAT per AZ, ≥2 tasks, autoscaling, CloudFront, deletion protection), enforced by the ENV-001…008 gate. Deployed live on 5 Dec (43 resources, HTTPS 200 via CloudFront, destroyed 43/43) and re-planned on 8 Dec | [`docs/ENVIRONMENTS.md`](docs/ENVIRONMENTS.md) (§ Verified on real AWS), [`docs/runs/static-site-staging-2026-12-05/`](docs/runs/static-site-staging-2026-12-05/) (deploy + destroy records), [`deployments/static-site-staging/`](deployments/static-site-staging/), [`docs/plan-reviews/static-site-staging-2026-12-08.md`](docs/plan-reviews/static-site-staging-2026-12-08.md), [`examples/staging/`](examples/staging/) |
| Dangling `.claude/skills` symlink | Real skill pack in `skills/` (6 skills + module index); `.claude/skills` links to it inside the repo | [`skills/`](skills/) |
| No human plan-review notes / rejected AI changes | 10 reviews with checklists and rejected or corrected AI choices, including 5 for the 11 Dec typed-approval runs (engineer's own notes on the Week 2 stack, Irona and BOS; engineer's decisions on Irona staging and BOS staging) | [`docs/plan-reviews/`](docs/plan-reviews/) |
| No CI policy run, no real blocked example | CI runs the policies; a plan from the **real AWS account** blocked by IP-015/IP-016 (wildcard Bedrock IAM) | [`docs/examples/blocked-plan/aws-bedrock-wildcard/`](docs/examples/blocked-plan/aws-bedrock-wildcard/) |
| Account ID in `backend.hcl`; no least-privilege pipeline IAM | Bucket injected at init; plan/apply/llmops IAM policies validated with IAM Access Analyzer (findings recorded); every risk-register entry has an owner and an expiry; exceptions for real-cloud apps are scoped to the app (and resource); generic scanner false positives apply by environment and name their compensating control; no standing delegated approval remains | [`docs/iam/`](docs/iam/), [`infra-pilot.aws.yaml`](infra-pilot.aws.yaml) (`accepted_risks`) |
| Hard-coded region/AZ defaults | Modules take region and zones from the provider | [`DECISIONS.md`](DECISIONS.md) |
| Single click for BOS and Irona (brief target) | Both internal apps deployed to the sandbox by `infra-pilot deploy` with the engineer's typed approval (11 Dec). **Irona** (Vercel + Supabase today) → ECS Fargate ARM64 behind an ALB open only to the operator's IP: 48 resources, ALB target healthy, `/.well-known/oauth-protected-resource` 200, `/sign-in` 200, `/` 500 without a real Supabase (expected). **BOS** (compose stack on one EC2 server today) → `ec2-compose-host` (t4g.large, SSM only, source bundle uploaded to S3 automatically, stack settings in SSM Parameter Store): 41 resources applied; **healthy**: all 4 images built on the host, 6 containers up, Mission Control `/mc/` 200 and `/api/mc/todo` 401 (request reaches the SalesOps API through Caddy; sign-in enforced). Engineer corrections recorded: production compose overlay (Gmail reader, Google sign-in) → bootcamp overlay; port 80 from `0.0.0.0/0` → operator IP. A bug found live (per-service env such as `DOCKER_HOST` written to the stack `.env`) was fixed with a regression test. Staging from the same modules, typed approvals: **Irona staging applied and verified** (HTTPS through CloudFront, 2 healthy replicas, health path 200; public by the engineer's decision); **BOS staging** applied partially (account Elastic IP quota reached while 3 stacks ran), then destroyed 35/35 after the agent lifted EC2 termination protection; not re-applied (time box). **All 11 Dec stacks destroyed with typed approvals; final AWS sweep: nothing left running** | [`docs/plan-reviews/irona-human-2026-12-11.md`](docs/plan-reviews/irona-human-2026-12-11.md), [`docs/plan-reviews/bos-human-2026-12-11.md`](docs/plan-reviews/bos-human-2026-12-11.md), [`docs/approvals/irona/`](docs/approvals/irona/), [`docs/approvals/bos/`](docs/approvals/bos/), [`deployments/irona-staging/`](deployments/irona-staging/), [`deployments/bos-staging/`](deployments/bos-staging/), [`internal/build/params.go`](internal/build/params.go), [`internal/pipeline/teardown.go`](internal/pipeline/teardown.go), [`docs/ENVIRONMENTS.md`](docs/ENVIRONMENTS.md) |
| Right service per component (context-aware delivery) | The agent keeps the platform an app runs on today, then chooses per component: compose server → `compose-host` ([`modules/aws/ec2-compose-host/`](modules/aws/ec2-compose-host/)), static site → `static` (S3 + CloudFront), pgvector → RDS; the Fargate-first tie-break is removed; the App Runner module stays in the library but no runtime maps to it (AWS closed App Runner to new customers). Gates added: plan-verified false positives for split S3 resources, review verdict GO / GO WITH CONDITIONS / NO-GO with a staging-vs-dev table, account guard, invented-value guard. Skill pack with role and never-do rules, workflow, conventions, review and 7 platform files; run index. LLM calls go directly to the Claude Code CLI on the subscription, with bounded retry and backoff | [`DECISIONS.md`](DECISIONS.md) ADR-0025, [`internal/scan/platform.go`](internal/scan/platform.go), [`internal/gates/s3verify.go`](internal/gates/s3verify.go), [`skills/infra-agent/`](skills/infra-agent/), [`docs/runs/INDEX.md`](docs/runs/INDEX.md), [`internal/llm/retry.go`](internal/llm/retry.go) |

### Weeks 1–2: verify in about five minutes (no cloud account needed)

| Check | Command | Expected |
|---|---|---|
| Go agent | `go vet ./... && go test ./...` | all packages ok |
| Terraform | `make ci-validate` | fmt ok, every root valid (64 roots, ~6–8 min) |
| Policies | `conftest verify --policy policies/terraform` | 50/50 tests pass |
| Module tests | `make module-test-offline` | 16 test files, 90 tests pass (mock providers; runs `terraform init` itself); the other 24 module test files run against the local emulators (`make module-test`) |
| Week 2 pipeline | `make llmops-test` | 145 passed, 1 skipped without the downloaded dataset (146 passed with it) (builds a light venv on first run, ~30 s) |
| Eval release gate | `go run ./cmd/infra-pilot eval --check evals/results/$(cat evals/results/LATEST)` | release gate: passed (the 3 run-to-run consistency gates are measured only by repeated runs, `make eval-reliability`; see EVALS §4.1) |

Everything above also runs in CI ([`ci/workflows/`](ci/workflows/), identical to `.github/workflows/` in the GitHub repository; the bootcamp submission tool refuses workflow files, so the copy is what travels with the submission); the exported results with run IDs, including the Week 3 commit `fbdbbc2` (8 jobs, all passed), are in [`docs/ci/CI-RUNS.md`](docs/ci/CI-RUNS.md).

### Weeks 1–2: limits
- One narrow task (3-class finance sentiment); the tuned model is a specialist, not a better general model.
- On CPU the self-hosted model costs more per request than the cheapest hosted model; its case is task quality and data staying in the account.
- MLX training is Apple-Silicon only; the portable path is the SageMaker job (same result).
- Claude on Bedrock needs the account's one-time Anthropic use-case form; Mistral Large 3 (675B), DeepSeek V3.2 and Gemini 3.8 Flash (Google, through the Gemini API) are the frontier-class references instead. Gemini 4 models were not run (cost and scope).
- **Approval mode of the live runs:** the 11 Dec runs (Week 2 stack deploy and destroy, Irona, BOS) were approved by the engineer typing `yes` in the terminal UI (`method: tui`); records: [`docs/approvals/llm-gateway-demo/20261211T060913Z.json`](docs/approvals/llm-gateway-demo/20261211T060913Z.json), [`20261211T064117Z.json`](docs/approvals/llm-gateway-demo/20261211T064117Z.json), [`docs/approvals/irona/`](docs/approvals/irona/), [`docs/approvals/bos/`](docs/approvals/bos/). Earlier real-AWS applies, faults and runbooks (Weeks 1–3, up to 8 Dec) used the *delegated* mode, which the engineer authorised in writing for each block of unattended runs; no typed `yes` record exists for those. The engineer reviewed every plan, the agent could only approve an opted-in app with 0 blocking findings, and the opt-in was revoked after each destroy. Since 12 Dec that unscoped list is refused (security finding M-12 closed): a delegation needs a scoped grant with a mandatory expiry, is never valid in prod and is never recorded as a human approval (`approval.delegations: []` in the shipped configs; `internal/approval/delegation.go`). Typed approval is the default and is tested (`internal/approval/approval_test.go`). Records: [`docs/approvals/`](docs/approvals/README.md).
