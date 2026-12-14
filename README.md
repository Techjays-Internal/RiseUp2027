# BOS Week 3: AgenticOps (local-only)

An incident-triage agent for BOS. Given an alert, it uses **read-only** tools over logs, metrics and deploy history, returns root-cause hypotheses with a confidence and the
evidence for each, and can only *propose* a fix from an allow-list of runbooks. A human approves, and the approval gate is enforced **in code**, not in the prompt.

Everything runs on a laptop, with the Python 3 standard library only. No cloud account, no GPU, no API key, no Terraform (security hold HCSEC-2026-64).
The agent's brain is a small open model (qwen2.5 on Ollama, from the Week 2 stack); recorded runs replay offline.

> **Read this first: what is real and what is not.** There are no real BOS logs here. The BOS repo was not available, so 44 incidents are **synthetic** (generated from known
> root causes) and 2 are **captured** from a real fault injected into the Week 2 Docker stack. Accuracy on synthetic incidents is *not* accuracy on production. See `HANDOVER.md`.

## Quick start (no setup, from a fresh clone)

```bash
make check         # 72 tests (gate, tools, agent loop, library, reproducibility) + tables regenerate identically
make demo          # one incident: triage -> proposal -> denied attempts -> human approval -> execute -> audit log
make eval-rules    # the rule-based baseline over all incidents (instant)
make eval-replay   # replay every recorded LLM run from evidence/cassettes (no model, no key)
```

Prerequisite: `python3` (3.9 or newer; tested on 3.9.6 and 3.14.6). Nothing to install. `make` is a convenience; every target is one `python3` command (see `Makefile`).

## Layout

```
bosops/            the kit: store.py (read-only tools) agent.py (loop+validation) rules_agent.py (baseline) gate.py (approval gate)
                   runbooks.py (specs+sim env) live.py (real docker/ollama actions) audit.py llm.py (Ollama/Gemini/cassette) evalrun.py report.py cli.py
incidents/         the library: one folder per incident (alert, logs/, metrics, deploys). Opaque ids. NO answers in here.
answers/           answer keys (root cause, expected runbook, label, tier). Unreachable from the agent's tools.
runbooks/          9 runbook specs (JSON): params allow-lists, preconditions, dry run, rollback, limits
policy/            taxonomy.json (known root causes -> fix runbook), guardrails.json (blast radius, limits)
templates/         reusable runbook / guardrail / taxonomy / test templates + how to adopt for another service
scripts/           generate_incidents.py, capture_incident.py (real faults), make_tables.py, demo.sh, live_demo.sh
tests/             unittest suite (no dependencies)
evidence/          committed raw results, cassettes (recorded LLM calls), traces, tables, triage reports, audit logs
DECISIONS.md LEARNINGS.md WRITEUP.md HANDOVER.md DEMO.md PROGRESS.md
```

## Running the agent

**Triage one incident** (rule baseline needs nothing; LLM variants replay from the cassette):

```bash
ls incidents | head                                   # opaque ids, e.g. inc-00b574
python3 -m bosops triage inc-00b574                                 # rule baseline, report to the terminal
python3 -m bosops triage inc-00b574 --variant v1-bare --llm cassette # replay a recorded LLM run (no model needed)
python3 -m bosops triage inc-00b574 --propose --show-truth --out evidence/reports/triage/inc-00b574.md   # also sends the fix to the gate
```

`--propose` validates the proposed runbook against the policy (allow-listed params, env, preconditions), runs its **dry run**, and stores a *pending* proposal. Nothing executes.

**The human side of the gate** (the agent has no way to call these):

```bash
python3 -m bosops status  <proposal-id>
python3 -m bosops approve <proposal-id> --as ajith     # signed, expires in 15 min, single use. 'agent', 'claude', strangers are refused
python3 -m bosops execute <proposal-id>                # re-checks everything, runs with a timeout, verifies, auto-rolls back on failure
python3 -m bosops rollback <proposal-id> --as ajith
python3 -m bosops audit                                # prints the hash-chained log and verifies it
```

State (proposals, audit log, approval key) lives in `state/`, which is gitignored. Committed copies of audit logs from demo and eval runs are in `evidence/audit/`.

**Live mode** (optional; needs the Week 2 Docker stack): `--live` makes `restart_service` really `docker restart bos-*` and `warm_model` really load the model into Ollama. The other seven runbooks always run
in the simulated environment and say `mode: simulated`. `make live-demo` shows it end to end.

**Record a new LLM run** (optional; needs Colima + the `bos-ollama` container with `qwen2.5:1.5b`):

```bash
colima start --cpu 2 --memory 4 --disk 20 && docker start bos-ollama
python3 -m bosops eval --variant v2-... --llm ollama --record     # appends to evidence/cassettes/<variant>.jsonl, writes evidence/results/<variant>.json
python3 scripts/make_tables.py                                    # regenerates evidence/reports/accuracy_table.md
```

## Offline / dry-run mode

Three layers, so nothing needs a live system:
1. **Incident replay.** The tools read recorded logs/metrics/deploys from `incidents/<id>/`; no service is touched.
2. **LLM replay.** `--llm cassette` serves every model response from `evidence/cassettes/`; a missing response is an error, never a silent live call.
3. **Action dry run.** Every runbook has a dry run that prints the plan and changes nothing; `execute` refuses without one.

## How it is built (one paragraph each; details in `DECISIONS.md`)

- **Evidence tools** (`store.py`): `get_alert`, `list_services`, `list_metrics`, `search_logs`, `get_metric`, `recent_deploys`. All reads, capped output, stable evidence ids (`log:brain:19`, `metric:name{labels}`, `deploy:2`, `alert`).
  No tool takes a path, URL or command. A hypothesis only counts as *grounded* if every id it cites was returned by a tool.
- **Hypotheses**: up to 3, each with a root cause from `policy/taxonomy.json`, a confidence, evidence ids, `confirm_with` and `rule_out_if`; plus an optional proposed fix.
- **Runbooks** (`runbooks/*.json` + `runbooks.py`): typed params that are allow-lists, preconditions, dry run, verify, rollback, per-hour limit, timeout.
- **Approval gate** (`gate.py`): see `DECISIONS.md`. The agent-side object has no approve/execute method; approval is an HMAC-signed, expiring, single-use record bound to the exact action; `execute` re-checks
  everything, times out, verifies and rolls back on failure. 36 tests cover the denials (`tests/test_gate.py`).
- **Guardrails** (`policy/guardrails.json`): allowed/forbidden environments, protected resources, named approvers, budgets for tool calls, LLM calls and time, action rate limits. Every value is justified in `DECISIONS.md`.
- **Traces**: every run writes every LLM output, tool call, validation result and final answer to `evidence/traces/<variant>/<incident>.jsonl`.

## Results

Local model qwen2.5:1.5b, n = 45 (44 synthetic + 1 real captured incident), one recorded run per variant, 95% Wilson intervals. Full table: `evidence/reports/accuracy_table.md`
(generated by `scripts/make_tables.py` from `evidence/results/*.json`; do not edit by hand). Discussion: `WRITEUP.md`; why each change was made: `DECISIONS.md` "Variant log".

| | top-1 root cause | 95% CI |
|---|---|---|
| rule-based baseline (no LLM, control) | 42/45 (93%) | 82-98% |
| v1 bare agent | 14/45 (31%) | 20-46% |
| v2 + tool examples (**worse, reverted**) | 7/45 (16%) | 8-29% |
| v3 + checklist | 17/45 (38%) | 25-52% |
| v4 + symptoms (**worse, reverted**) | 8/45 (18%) | 9-31% |
| v5 + loop guard (best LLM) | 18/45 (40%) | 27-55% |
| v6 + repair turn | 17/45 (38%) | 25-52% |
| v7 + timing rule | 14/45 (31%) | 20-46% |
| v8 + calibration rule | 13/45 (29%) | 18-43% |

**Honest reading:** the small local model is not good enough to triage unattended, and the prompt changes (except the harness-level loop guard) did not measurably help; the rule baseline's 93% is flattered because the same
person wrote the rules and the synthetic incidents (it gets the one *real* incident wrong). What is reusable is the safety layer and the replayable evaluation. See `HANDOVER.md`.

## Teardown

```bash
make clean-state                  # delete local proposals / approval key / audit state
docker stop bos-ollama bos-grafana   # Week 2 containers (restart policy brings them back with Colima)
colima stop
```

## What is local and what would need the cloud

All of this is local. Nothing here needs the cloud. In a real BOS deployment the agent would read from the actual log/metric stores (CloudWatch, Prometheus, Loki...) instead of recorded folders, approvals would be
signed by an identity the agent's host cannot read, and `restart_service`/`rollback_deploy` etc. would call real APIs. None of that is built or tested here.
