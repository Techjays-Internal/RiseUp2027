# LLMOps operations: release, registry, monitoring and rollback

Status: final (8 Dec 2026). Owner: platform engineering. Applies to the fine-tuned finance-sentiment
model (`qwen-finance-ft`) served by `stacks/llm-gateway-demo` (see `docs/LLMOPS-BLUEPRINT.md` for the
architecture and `llmops/README.md` for training).

## 1. Purpose and scope

This document defines how a fine-tuned model version moves from training to production, how it is
watched once it serves traffic, and how it is rolled back. It covers four controls:

| Control | Implementation | Evidence |
|---|---|---|
| Release gate | `llmops/pipeline/publish_model.py` (wrapper `publish_model.sh`), policy `llmops/pipeline/release.json` | PASS/FAIL table; the result is stored in the model card |
| Model registry | `llmops/pipeline/registry.py` (S3, immutable versions, `PRODUCTION` pointer) | `registry.py list`; `PRODUCTION` records the previous version |
| Canary and drift monitoring | `llmops/pipeline/canary.py` + `llmops/pipeline/golden_set.jsonl` | CloudWatch namespace `InfraPilot/LLMCanary`; JSON result file |
| Rollback | Week 3 runbook `runbooks/ecs-rollback-task-definition.yaml`, or `registry.py rollback` + redeploy | Runbook audit trail; `PRODUCTION.reason` |

Tests: `llmops/pipeline/tests/test_release.py`, `test_registry.py`, `test_canary.py` (no network;
S3 and CloudWatch are stubbed with botocore `Stubber`).

## 2. Lifecycle

```
 train (MLX / SageMaker) ─> convert + quantise (convert-<tag>.json records sha256)
        │
        ▼
 score full test split (score.py, 500 items) ─> results/<tag>-ft-q4-test-0shot.json
        │
        ▼
 RELEASE GATE (publish_model.py) ──FAIL──> stop, nothing published
        │ PASS
        ├─> registry push   models/qwen-finance-ft/v<YYYYMMDD>-<sha8>/   (immutable)
        ▼
 publish into image context  stacks/llm-gateway-demo/model/{model.gguf, .sha256, model-card.json}
        │
        ▼
 infra-pilot deploy llm-gateway-demo   (image build re-checks sha256; plan review; human approval)
        │
        ▼
 CANARY (canary.py, golden set through the gateway) ──FAIL──> ROLLBACK (section 7)
        │ PASS
        ▼
 registry promote  ─> models/qwen-finance-ft/PRODUCTION = this version (previous version recorded)
        │
        ▼
 scheduled canary (section 6.4) + CloudWatch alarms ──breach──> infra-pilot triage / ROLLBACK
```

Every model version is an immutable container image. The sha256 of the GGUF is checked four times:
against the conversion record (gate), by the registry on `pull`, by the image build
(`sha256sum -c` in `stacks/llm-gateway-demo/model/Dockerfile`), and it is recorded in the model card
served inside the image (`/models/model-card.json`).

## 3. Release policy (`llmops/pipeline/release.json`)

The policy is a committed file. A change to a threshold is a reviewed code change.

| Key | Value | Meaning |
|---|---|---|
| `release_gate.floor` | 0.80 | Minimum test-split macro F1 (the best hosted alternative, Nova Micro, scores 0.800) |
| `release_gate.max_regression` | 0.01 | A candidate may be at most 0.01 macro F1 below the current model |
| `release_gate.min_test_items` | 500 | The score must come from the full test split, not a partial run |
| `release_gate.max_invalid_rate` | 0.02 | At most 2% of answers may be outside the three labels |
| `canary.floor` | 0.80 | Minimum macro F1 on the golden set, live |
| `canary.baseline_macro_f1` | 0.9397 | Golden-set macro F1 of the released model, computed offline from its test score file |
| `canary.max_drop_from_baseline` | 0.10 | Drift limit: live golden-set macro F1 may not fall more than this below the baseline |
| `canary.max_error_rate` | 0.05 | Request errors tolerated in one canary run |
| `canary.max_p95_ms` | 8000 | p95 latency limit for one canary run (CPU serving, 2 parallel requests) |
| `canary.golden_set_sha256` | sha256 | The canary refuses to run if the golden set was edited |

## 4. Release gate

```sh
cd llmops/pipeline
./publish_model.sh qwen2.5-1.5b --gate-only            # evaluate only, change nothing
./publish_model.sh qwen2.5-1.5b                        # gate, then publish into the stack's image context
./publish_model.sh qwen2.5-1.5b --compare-registry     # also gate against registry PRODUCTION (AWS read)
```

| # | Check | Fails when |
|---|---|---|
| 1 | artefact sha256 | The GGUF's sha256 differs from `results/convert-<tag>.json`, or the record is missing |
| 2 | full test evaluation | The score file has fewer than 500 items, or the wrong split or shot count |
| 3 | invalid answers | More than 2% of answers are not a label |
| 4 | macro F1 floor | Test macro F1 < 0.80 |
| 5 | no regression vs published card | Macro F1 < (card in `stacks/llm-gateway-demo/model/model-card.json`) − 0.01 |
| 6 | no regression vs registry PRODUCTION | Same rule against the registry's production card (with `--compare-registry`, and always on `registry.py push`) |

Output for the current model (8 Dec 2026):

```
CHECK                            RESULT  DETAIL
artefact sha256                  PASS    file ec5b76b31370 vs convert record ec5b76b31370
full test evaluation             PASS    n=500 (min 500), split=test, shots=0
invalid answers                  PASS    0.000 (max 0.02)
macro F1 floor                   PASS    0.8578 >= 0.8
no regression vs published card  PASS    0.8578 vs 0.8578 (max drop 0.01)
RELEASE GATE: PASS
```

Any FAIL exits with code 1 and copies nothing. On PASS the tool writes `model.gguf`,
`model.gguf.sha256` (in `sha256sum -c` format) and `model-card.json`. The card holds the version,
sha256, base model, dataset and licence, test metrics, the score file path, the training commit and
the full gate result. `model.gguf` is git-ignored; the sidecar and the card are committed.

## 5. Model registry

### 5.1 Layout
Bucket: `$LLMOPS_BUCKET`, or `infra-pilot-week2-<account>` (Terraform in `llmops/infra`: private,
SSE-S3, TLS-only, versioned). Account IDs are masked in all tool output.

```
models/qwen-finance-ft/v20261208-ec5b76b3/model.gguf          multipart upload, sha256 in object metadata
models/qwen-finance-ft/v20261208-ec5b76b3/model.gguf.sha256
models/qwen-finance-ft/v20261208-ec5b76b3/scores.json         test-split score summary used by the gate
models/qwen-finance-ft/v20261208-ec5b76b3/model-card.json     written last: marks the version complete
models/qwen-finance-ft/PRODUCTION                             {"version","sha256","previous","promoted_at","promoted_by","reason"}
```

Rules enforced by `registry.py`:
- A version is `v<YYYYMMDD>-<first 8 hex of sha256>`. A version that does not match the file's sha256 is rejected.
- Versions are immutable. Pushing different bytes to an existing version fails. Pushing the same bytes again reuses the existing version and uploads nothing.
- `push` runs the release gate first (against the stack's card and registry PRODUCTION).
- A version without `model-card.json` (an interrupted push) is not listed and cannot be promoted. A failed multipart upload is aborted.
- `pull` verifies the downloaded GGUF against the sidecar and the card, and deletes it on mismatch.
- `push`, `promote` and `rollback` are dry runs unless `--execute` is given.

### 5.2 Commands
```sh
export AWS_PROFILE=infra-pilot AWS_REGION=us-east-1
python registry.py push --tag qwen2.5-1.5b              # dry run: gate + upload plan
python registry.py push --tag qwen2.5-1.5b --execute    # upload (about 1 GB, 64 MiB parts)
python registry.py list                                 # versions, macro F1, * = PRODUCTION
python registry.py promote --version v20261208-ec5b76b3 --execute
python registry.py pull --version production --dest /tmp/model   # verified download
python registry.py rollback --execute                   # PRODUCTION -> its recorded previous version
```

### 5.3 Permissions
| Actor | Actions | Resource |
|---|---|---|
| Release engineer (push, promote) | `s3:GetObject`, `s3:PutObject`, `s3:AbortMultipartUpload`, `s3:ListBucket` (prefix `models/*`) | Week 2 bucket |
| Canary runner | `cloudwatch:PutMetricData` with `cloudwatch:namespace = InfraPilot/LLMCanary` | `*` (CloudWatch has no resource ARNs) |

## 6. Canary and drift monitoring

### 6.1 Golden set
`llmops/pipeline/golden_set.jsonl`: 50 fixed, labelled items (15 bearish, 15 bullish, 20 neutral;
seed 2026) taken from the test split (`llmops/data/test.jsonl`), which is the validation split of
`zeroshot/twitter-financial-news-sentiment` (MIT licence, public financial headlines and tweets).
The test split has no overlap with the training data (leakage check in `prepare.py`). The class mix is
balanced so that macro F1 is stable on 50 items. The file is rebuilt reproducibly with
`python canary.py build-golden`; its sha256 is pinned in `release.json`. The released model scores
0.9397 macro F1 on it (computed offline from the test score file, no extra requests).

### 6.2 Running the canary
```sh
export LITELLM_MASTER_KEY=...           # the gateway key (Secrets Manager secret litellm-master-key); never printed
python canary.py run --base-url http://<alb-dns>/v1 --route finance-local --put-metrics \
  --out ../results/canary-$(date +%Y%m%d-%H%M).json
python canary.py run --base-url http://localhost:4000/v1                 # local docker compose stack
```

The canary uses the same system prompt and label parser as the offline evaluation (`score.py`,
`common.py`), so live and offline numbers are comparable.

| Exit | Status | Meaning | Action |
|---|---|---|---|
| 0 | PASS | Macro F1 ≥ 0.80, within 0.10 of the baseline, errors ≤ 5%, p95 ≤ 8 s | Promote (release) or nothing (scheduled run) |
| 1 | FAIL | Quality, drift, error rate or latency outside the policy | Roll back (section 7) |
| 2 | ERROR | Every request failed, or the golden set was modified | Check gateway health first (`infra-pilot triage llm-gateway-demo`) |

### 6.3 Metrics (`--put-metrics`)
Namespace `InfraPilot/LLMCanary`, dimension `Route` (the gateway alias: `finance-local`, `finance`,
`nova-micro`, ...). One data point per run:

| Metric | Unit | Alarm suggestion |
|---|---|---|
| `MacroF1` | None | `< 0.80` for 1 of 1 periods |
| `Accuracy` | None | dashboard only |
| `CanaryPass` | Count (1/0) | `< 1` for 2 of 2 periods; missing data = breaching (the canary stopped running) |
| `Errors`, `ErrorRate`, `InvalidAnswers` | Count / None | `ErrorRate > 0.05` |
| `LatencyP50`, `LatencyP95` | Milliseconds | `LatencyP95 > 8000` |

Example alarm (create through Terraform in the stack's monitoring, or once by hand in dev):

```sh
aws cloudwatch put-metric-alarm --alarm-name llm-gateway-demo-canary-quality \
  --namespace InfraPilot/LLMCanary --metric-name MacroF1 --dimensions Name=Route,Value=finance-local \
  --statistic Minimum --period 3600 --evaluation-periods 1 --threshold 0.80 \
  --comparison-operator LessThanThreshold --treat-missing-data breaching \
  --alarm-actions <sns-topic-arn>
```

An alarm on the stack's SNS topic is picked up by `infra-pilot watch llm-gateway-demo`, which starts
Week 3 triage with the alarm as evidence.

### 6.3a Stack alarms: p95 latency and spend
Created by the stack itself (`deployments/llm-gateway-demo/terraform/main.tf`, module `cloudwatch-alarms`) and shown
first on the dashboard ("Key alarms: p95 latency and spend"); output `key_alarms` lists their names and ARNs.

| Alarm | Fires when | First action |
|---|---|---|
| `llm-gateway-demo-gateway-response-time-p95` | ALB target p95 > 3 s in 3 of 5 minutes | Check model running tasks and autoscaling activity (max 3); then switch `finance` to the hosted route (§7.3) |
| `llm-gateway-demo-gateway-bedrock-spend` | Estimated Bedrock spend > 0.19 USD/h (token counts x list price) in 3 of 5 five-minute periods | Find the caller and route (dashboard Bedrock panels); lower the route's `rpm` or move traffic to `finance-local` |

Both are named `llm-gateway-demo-…` and tagged `app = llm-gateway-demo`, `service = gateway`, which is how
`infra-pilot watch llm-gateway-demo` finds them (no code change needed). Thresholds and their sources:
`docs/LLMOPS-BLUEPRINT.md` §4 "Scaling and alarms".

**Limitation: the spend alarm cannot tell callers apart.** It is computed from the `AWS/Bedrock`
`InputTokenCount`/`OutputTokenCount` metrics, which are per model and account-wide. The gateway's own calls
and direct Bedrock calls by any other identity in the same account and region (an evaluation run, a
notebook, another stack) add up in the same metric. On 12 Dec 2026 (drill 2a) the alarm fired for an
evaluation run that never touched the gateway (0 ALB requests). Before acting on it:

1. Attribute the calls: CloudTrail `bedrock` `InvokeModel`/`Converse` events by caller. The gateway calls
   with its ECS task role; a human IAM user or another role is a direct caller.
2. Compare with the gateway's own traffic: ALB `RequestCount` and the gateway logs for the hosted routes.
3. Scaling or switching the gateway does not reduce spend that does not pass through it: escalate.

LiteLLM publishes no per-caller token metric of its own in this stack, so there is no gateway-only spend
alarm. Per-caller attribution needs Bedrock model invocation logging or a dedicated account for the stack
(not built: infrastructure change). `infra-pilot triage` adds the same note to the evidence of every
spend alarm, so the AI and the engineer see the limit before proposing a runbook.

### 6.4 Schedule
The canary is a short CLI job (50 requests, about 1 minute on CPU). Recommended schedules:

| Option | How | When to use |
|---|---|---|
| EventBridge Scheduler → ECS `RunTask` | A one-off Fargate task in the stack's cluster and private subnets, with a small image (python:3.12-slim + `llmops/pipeline`), command `python canary.py run --base-url http://<internal-alb>/v1 --put-metrics`, key from Secrets Manager via the task definition `secrets`, task role limited to `cloudwatch:PutMetricData` on the namespace. Schedule `rate(1 hour)` | Production: runs inside the VPC, no extra credentials |
| GitHub Actions `schedule` | Workflow with `on: schedule: - cron: "0 * * * *"` and `workflow_dispatch`; OIDC role (`aws-actions/configure-aws-credentials`) with `cloudwatch:PutMetricData` only; gateway key in a repository secret; step `python llmops/pipeline/canary.py run --base-url ${{ vars.GATEWAY_URL }}/v1 --put-metrics`; a non-zero exit fails the run and notifies the owner | Dev and demos where the gateway is public |
| cron on an operator host | `0 * * * * cd llmops/pipeline && ./venv/bin/python canary.py run ... --put-metrics` | Local testing only |

Run the canary also once right after every deployment (section 2), before `promote`.

## 7. Rollback

Choose the fastest path that restores a known-good model. All paths are approval-gated.

### 7.1 Fast path: previous task definition revision (minutes)
Each published model is a separate image, so the previous ECS task definition revision of the
`model` service still references the previous model.

1. `infra-pilot triage llm-gateway-demo`. Triage collects evidence (alarms, canary result, logs) and
   proposes a runbook. For a bad model release it proposes `ecs-rollback-task-definition` with
   `service=model` (cluster `llm-gateway-demo`, family `llm-gateway-demo-model`).
2. Approve. The runbook moves the service to the newest ACTIVE revision older than the current one
   and waits until the service is stable (`runbooks/ecs-rollback-task-definition.yaml`).
3. Re-run the canary (section 6.2). It must PASS.
4. Record the rollback in the registry so the pointer matches what serves traffic:
   `python registry.py rollback --execute`.

Note: the next `infra-pilot deploy` re-applies the Terraform-defined revision. Complete 7.2 before
the next deploy, or the bad model returns.

### 7.2 Durable path: re-publish the previous registry version (one deploy)
```sh
python registry.py list                                         # find the previous good version
python registry.py pull --version <previous> --dest ../../stacks/llm-gateway-demo/model   # sha256 verified
infra-pilot deploy llm-gateway-demo                             # image rebuilt with the previous model
python canary.py run --base-url http://<alb-dns>/v1 --put-metrics
python registry.py promote --version <previous> --execute       # if 7.1 step 4 was not done
```

### 7.3 Mitigation without a model change
If no good self-hosted version is available, route traffic to the hosted model while the issue is
investigated: runbook `llm-switch-to-hosted` (`service=gateway`, `LLM_PRIMARY_ROUTE`). Reverse with
`llm-switch-to-local` once a good model is deployed.

### 7.4 Decision table
| Symptom | First action |
|---|---|
| Canary FAIL (quality or drift) right after a model release | 7.1, then 7.2 |
| Canary FAIL on latency only | `infra-pilot triage` (scale gateway or model, raise memory); no model rollback |
| Canary ERROR (no answers) | `infra-pilot triage` (restart model, check health); 7.3 if prolonged |
| Gradual drop over days with the same version | Data drift: keep serving, collect new labelled data, retrain; 7.3 if below the floor |

## 8. Operating checklist for a release

1. `./publish_model.sh <tag> --gate-only` → PASS.
2. `python registry.py push --tag <tag> --execute`.
3. `./publish_model.sh <tag> --compare-registry` (writes the image context); commit the card and sidecar.
4. `infra-pilot deploy llm-gateway-demo` (review the plan, approve).
5. `python canary.py run ... --put-metrics --out ../results/canary-<date>.json` → PASS.
6. `python registry.py promote --version <version> --execute`.
7. Confirm the scheduled canary and the `InfraPilot/LLMCanary` alarms are active.

## 9. Known limitations

- The Week 2 bucket expires objects after 30 days (lifecycle rule in `llmops/infra/main.tf`, set for
  disposable coursework). For long-lived use, exclude `models/` from that rule (or use a separate
  registry bucket), otherwise old versions and the `PRODUCTION` pointer expire.
- The golden set is 50 items: one wrong answer moves macro F1 by about 0.02–0.03. It detects clear
  regressions and drift, not small ones; the release gate on the full 500-item test split remains the
  quality decision.
- Drift is measured against a fixed labelled set. Shift in real traffic (new tickers, new phrasing) is
  only visible after new labelled data is collected; label a sample of production inputs regularly.
- One model, one task. The registry stores one model name; more models work through `--name`.

## Live-run checklist (Week 2 review feedback; not yet measured)
Run on the dev stack after the human-approved deploy, then destroy the same day:

1. `make llmops-bench-matrix LLMOPS_GATEWAY_URL=http://<alb>/v1` → `llmops/results/bench-matrix-aws-matrix.md`
   (all four routes at 1, 4, 8 in parallel; about 15 min with the 65 s gaps).
2. `make llmops-cold-start LLMOPS_GATEWAY_URL=http://<alb>/v1` → `llmops/results/cold-start-{model,gateway}-aws.json`.
3. Check the autoscaling target and both key alarms exist (`aws application-autoscaling describe-scaling-policies
   --service-namespace ecs`, dashboard first widget), and that `infra-pilot watch llm-gateway-demo` lists the spend alarm.
4. Replace the "to be measured in the live run" entries in `docs/LLMOPS-BLUEPRINT.md` §4 with the measured values.

## Evidence: live drills (8 Dec 2026)
| Drill | Result | Record |
|---|---|---|
| Quality canary through the live, hardened gateway (50-item golden set) | macro F1 0.921, 0 errors, PASS; metrics in `InfraPilot/LLMCanary` | `llmops/results/canary-20261208-live.json` |
| Rollback: bad model revision (`model-oom`, 256 MiB) → triage → `ecs-rollback-task-definition` (approved) | `:4 → :3`, re-verify 4/4 healthy (before 3/4); canary PASS after rollback | `llmops/results/drill-20261208-rollback.md`, `canary-20261208-after-rollback.json` |
| Registry | `v20261208-ec5b76b3` pushed (release gate PASS), promoted to PRODUCTION, pull verified by sha256 | `llmops/results/registry-list-20261208.md` |
