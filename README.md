# BOS incident-triage agent (RiseUp 2027 DevOps, Week 3: AgenticOps)

An agent that triages BOS alerts, including the Week 2 model-serving stack. It reads logs, metrics and
recent deploys through read-only tools. It returns root-cause hypotheses that cite specific evidence,
each with a confidence and what would confirm or rule it out, and suggests one allow-listed runbook or
escalates. It can't change anything itself. A suggestion becomes a proposal that the gate validates and
dry-runs, and only a named human can approve it before it executes.

Everything runs offline from a fresh clone: recorded incidents, recorded model responses (replayed
byte for byte) and a simulated BOS for the actions. No cloud account, GPU or API key is needed.

## Quick start (no key, no network)

Prerequisites: Python 3.10+ (standard library only), `make` optional.

```
python incidents/build_library.py               # rebuild the 12 incidents (deterministic)
python -m unittest discover -s tests            # 21 tests: gate refusals, rollback, agent-loop guardrails
python eval/run_eval.py --prompt v1             # replay the recorded v1 runs and score them
python eval/run_eval.py --prompt v2             # replay v2 (one change from v1) and score it
python eval/compare.py                          # before/after table -> results/eval/BEFORE_AFTER.md
python -m triage.agent incidents/INC-02         # one incident: prints the agent's report (replay)
python runbooks/cli.py INC-05                   # the approval gate: dry run, then asks a human to approve
```

Or `make check`, `make eval`, `make demo INC=INC-05`.

## Recording new runs (needs a key)

Put `GEMINI_API_KEY=...` in `.env` (gitignored; see `.env.example`), then add `--mode record`:

```
python eval/run_eval.py --prompt v2 --mode record
```

Recording overwrites `results/cassettes/<prompt>/`. Replay checks every request against the recording's
hash, so a changed prompt, tool or incident fails loudly instead of quietly replaying old answers.

## How it fits together

```
incidents/INC-xx/         alert.json, logs/*.log, metrics.json, deploys.json  (agent-readable)
                          truth.json                                         (scorer only)
triage/tools.py           5 read-only tools; every item carries an evidence id
triage/agent.py           model <-> tools loop, tool-call and time budget, report validation, trace
triage/prompt.py          system prompt v1, and v2 = v1 + one change (DECISIONS.md D67)
runbooks/catalog/*.json   6 allow-listed, parameterised runbooks: preconditions, steps, rollback
runbooks/gate.py          propose -> dry_run -> approve (humans only) -> execute (+ rollback), audit log
runbooks/sim.py           simulated BOS state the runbooks act on
runbooks/cli.py           human approval at the terminal
guardrails/policy.json    environments, approvers, rate limits, timeouts, agent budgets
eval/run_eval.py          run + score the library; reports, traces, gated proposals
templates/                runbook and policy templates for another service
results/                  cassettes, traces, triage reports, audit logs, scores, demo transcripts
```

## Where the evidence is

| What | File |
|---|---|
| Incident library | `incidents/README.md` |
| Triage report per incident | `results/reports/<prompt>/INC-xx.md` |
| Step-by-step trace of every run | `results/traces/<prompt>/INC-xx.jsonl` |
| Accuracy, before and after one change | `results/eval/BEFORE_AFTER.md`, `results/eval/scores-*.csv` |
| Every proposal, dry run, approval and action | `results/actions/audit-*.jsonl` |
| The gate refusing the agent | `results/demo/gate-refusal.txt`, `tests/test_gate.py`, `tests/test_agent_loop.py` |
| The gate with a human approval | `results/demo/gate-approved.txt` |
| Handover for the BOS team | `HANDOVER.md` |

Also: `DECISIONS.md` (D63 onward), `EXCEPTIONS.md`, `LEARNINGS.md`, `WRITEUP.md`.

## Tear down

Nothing is created in any cloud account by this week's code. The Week 2 GPU host is a separate
project (`../RISeUP_week2`); see its README for the destroy plan.
