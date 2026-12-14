# Week 3 final runs: owner guide

You run one script and type every approval yourself. The script prints what each step does and how long
it takes, then waits for Enter. infra-pilot makes every change to AWS and asks you to type `yes`. The script
never approves anything and refuses to start if a delegation or auto-approval is configured.

## Prerequisites

| Need | Check |
|---|---|
| Run from the main checkout (the one with `stacks/llm-gateway-demo/model/model.gguf`, which is git-ignored) | `ls stacks/llm-gateway-demo/model/model.gguf` |
| AWS sandbox signed in on the **default** profile. Every other profile is refused (`infra-pilot` always, plus any named in `INFRA_PILOT_DENY_PROFILES`, for example `<org-parent-profile>`), and so are credentials set in environment variables | `aws login`, then `unset AWS_PROFILE AWS_ACCESS_KEY_ID AWS_SESSION_TOKEN` |
| No delegation: `approval.delegations: []` in `infra-pilot.aws.yaml`, `INFRA_PILOT_DELEGATED_APPROVAL` unset, `runbooks.auto_approve_safe_in_dev` off | preflight checks all three |
| Claude Code CLI signed in, plus Docker Desktop running, terraform, Go, python3 | preflight |
| LLMOps venv for the bench step | `make llmops-setup` (once) |
| A real terminal (approvals need a TTY). Keep the Mac awake for about 2 hours | — |

## Start

```sh
scripts/week3-final-runs.sh --account <12-digit sandbox account ID>
```

Before you start, `--plan` shows what every step does and `--list` shows each step's status. The account
ID is only compared with `aws sts get-caller-identity`. It is never written to disk and is shown masked
(`****1234`).

## Steps, what you type, durations

| # | Step | What happens | You type | Est. |
|---|---|---|---|---|
| 1 | `preflight` | Checks the profile and account, confirms nothing is delegated, checks tools. Writes `infra-pilot.final-runs.yaml` (the AWS config with `profile: default`, git-ignored) | Enter | 3 min |
| 2 | `deploy` | `infra-pilot deploy llm-gateway-demo`. Your IP is detected and confirmed for the ALB (`TF_VAR_operator_cidrs`) | `yes` (IP), then **`yes`** on the plan approval screen | 23 min |
| 3 | `alarms` | `watch --once`. The p95 latency and Bedrock spend alarms must both be visible to watch | Enter | 2 min |
| 4 | `drill1-model-down` | Fault `model-down` (model desired count 0). The alarm fires, watch starts triage | **`yes`** (fault), then **`no`** to the runbook (deliberate decline). The script confirms nothing changed | 9 min |
| 5 | `drill1-heal` | `triage --alarm <same alarm>` (watch triggers only once per entry into ALARM). Expected runbook: `ecs-scale-service service=model count=1` | **`yes`** (runbook) | 7 min |
| 6 | `drill2-latency` | Fault `model-slow` plus 3 parallel requests through the gateway. The p95 alarm fires while the health checks still pass, and watch starts triage. Expected runbook: `ecs-rollback-task-definition service=model` | **`yes`** (fault), **`yes`** (runbook) | 14 min |
| 7 | `drill3-bad-deploy` | Fault `model-oom`: a new model revision with a 256 MiB limit is rolled out outside the pipeline, which is the bad deploy. The task alarm fires, watch starts triage. Expected runbook: `ecs-rollback-task-definition service=model` | **`yes`** (fault), **`yes`** (runbook) | 11 min |
| 8 | `bench` | `make llmops-bench-matrix` (4 routes at 1, 4 and 8 in parallel), then `make llmops-cold-start` | `yes` (cold start changes task counts) | 28 min |
| 9 | `destroy` | `infra-pilot destroy llm-gateway-demo` | **`yes`** on the DESTROY screen | 7 min |
| 10 | `sweep` | Read-only check that no cluster, ALB, NAT gateway or tagged resource is left | Enter | 2 min |
| 11 | `evidence` | Collects, redacts and checks the records, then opens `OWNER-REVIEW.md` | Your review notes and sign-off | 3 min |

**Total: about 109 min of steps.** Without the bench step (28 min), the core path takes about 80 min.

In drills 1 to 3, after the fault the script also waits for the guardrails' 10-minute cooldown between
runbooks before it polls watch, because a triage started inside the cooldown escalates without asking.
After each healing runbook it waits up to 10 minutes for the alarm to return to OK. Before each fault it
waits until no alarm is in ALARM, because watch triggers only on a new entry into ALARM.

Your public IP must stay in the stack's `operator_cidrs` (the ALB allows only the address of the deploy).
The preflight and every drill step and the bench step compare your current public IP with the ALB's allowed
CIDRs (read-only). If your IP changed, the step stops with "checks will fail because your IP changed":
redeploy with the new address (`--only deploy`, it asks to confirm the detected IP), then resume. Check it
at any time with `scripts/week3-final-runs.sh --check-ip`. `infra-pilot triage` and `watch` run the same
check and mark gateway checks that time out for this reason as "unreachable from operator (IP not allowed)":
they escalate and never count toward a hard stop (12 Dec drill 1b).

Only type `yes` after reading the screen: the alarm, root cause, confidence, the exact steps
("Will do …"), and for the deploy the plan review. Anything other than `yes` declines.

## Resume

Progress is stored in `.infra-pilot/final-runs/state`. If you run the same command again, it re-checks
the preflight and continues at the first step that is not done. To pick the step yourself:

```sh
scripts/week3-final-runs.sh --account <id> --from drill2-latency   # restart at a step
scripts/week3-final-runs.sh --account <id> --only sweep            # one step only
```

Ctrl+C stops at any point and prints the resume command. Note that drill2's traffic generator stops with
the script.

## If a step fails

| Symptom | Do this |
|---|---|
| Preflight refuses (profile, account, delegation, tool) | Fix what it names, then run the same command again |
| `deploy` fails | Open the log link it prints, fix the cause, then `--from deploy` (it re-plans, and you approve again) |
| No triage within the poll window | Check the alarm in the CloudWatch console. If it is firing, run `scripts/infra-pilot --config infra-pilot.final-runs.yaml triage llm-gateway-demo --alarm <name>` yourself, then `--from` the next step |
| Triage escalates (`handoff.md`) | Read the handoff. Usually it is the cooldown or low confidence. Wait, then `--from` the same step (the fault may say "already in the fault state"; heal by hand with the expected runbook through `triage --alarm`) |
| A runbook hard-stops | Stop the drills. For 24 h only a typed approval can run the next runbook, which is fine here. Check the service, then continue or go to `--from destroy` |
| Alarm not back to OK after 10 min | Choose whether to continue. The collector fails on it unless you pass `--allow-alarm-not-ok`, and then it records a warning |
| Anything leaves the stack running | Always finish with `--from destroy`, then `--only sweep` |

## Evidence

The `evidence` step runs `scripts/collect-final-runs-evidence.sh` for the window from the preflight time.
It writes `docs/runs/week3-final-<date>/`, which contains:

- `runs/<run>/`: approval.json, result.json, proposal.json, evidence.md, investigation.md, handoff.md,
  actions.log and trace.jsonl for every deploy, fault, watch, triage and destroy in the window. Runs from
  before the window are ignored, so delegated drills from earlier the same day are not mixed in.
- `README.md` has these tables:
  - Drills: drill, step, alarm, root cause, confidence, runbook, approver method, MTTR (alarm to healed), fault to healed, healed, alarm back to OK.
  - The deliberate decline.
  - Every approval with its fingerprint check.
  - All runs, the bench results, the cold-start results and the sweep.
- `OWNER-REVIEW.md` is your review, from [the template](OWNER-REVIEW.template.md). Re-running the collector keeps your notes.

The collector **fails and writes nothing** in any of these cases:

- An approval is not a typed human approval (`terminal` or `tui`), or it carries a delegation.
- An approval fingerprint does not match the approved and executed steps (or, for a deploy or destroy, the run's plan).
- The declined triage recorded an approval, ran a step or logged a changing command.
- A triage was not started by an alarm.
- An alarm never returned to OK.
- An account ID or ALB hostname survives redaction.

Public IPs are redacted too. Re-run it by hand with
`scripts/collect-final-runs-evidence.sh --since <YYYYMMDDTHHMMSSZ> --account <id>`. The `since` value is in
`.infra-pilot/final-runs/state`.

Review the folder, fill in `OWNER-REVIEW.md`, add a row to [INDEX.md](INDEX.md), then commit.

Offline tests of both scripts: `make final-runs-test`.
