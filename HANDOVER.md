# Handover note for the BOS team: AgenticOps kit (Week 3)

**One line:** the *safety layer* (read-only tools, approval gate, runbook specs, audit log, replayable evaluation) is solid and reusable today. The *triage intelligence* is not ready to
be trusted on real incidents: a small local model is far less accurate than a plain rules engine on this data, and none of the accuracy numbers come from real BOS logs.

## 1. How to run each piece

| piece | command | needs |
|---|---|---|
| everything is consistent | `make check` | python3 |
| the gate and the "what if the agent misbehaves" tests | `cd tests && python3 -m unittest test_gate -v` | python3 |
| offline end-to-end demo | `make demo` | python3 |
| triage one incident (rules / replayed LLM) | `python3 -m bosops triage <incident> [--variant v8-calibrated --llm cassette] [--propose]` | python3 |
| human approval / execute / rollback / audit | `python3 -m bosops approve\|execute\|rollback\|audit ...` | python3 |
| rebuild the numbers | `python3 scripts/make_tables.py` | python3 |
| record a new LLM run | `scripts/run_variants.sh qwen2.5:1.5b <variant>` | Colima + `bos-ollama` + model |
| real restart through the gate | `make live-demo` | Colima + `bos-gateway` container |
| capture a real fault as an incident | `python3 scripts/capture_incident.py oom` | Colima + `bos-ollama` |
| adopt for another service | `templates/README.md` | - |

## 2. What is ready to adopt

| asset | status | evidence |
|---|---|---|
| **Approval gate** (`bosops/gate.py`): signed, expiring, single-use approvals; agent side has no approve/execute; env/rate/precondition/timeout/rollback enforced at execute time | **Ready** as a design and reference implementation. 36 tests cover the denials. | `tests/test_gate.py`, `evidence/transcripts/demo_offline.txt` |
| **Audit log** (hash-chained JSONL) | Ready for a pilot (tamper-*evident*; see gaps) | `evidence/transcripts/`, `python3 -m bosops audit` |
| **Runbook spec format** (typed allow-list params, preconditions, dry run, verify, rollback, limits) + 9 specs | Ready as a template. The executors for 7 of 9 are simulations. | `runbooks/`, `templates/` |
| **Read-only evidence tools with stable ids + grounding check** | Ready as a pattern; the log/metric readers must be re-pointed at real stores | `bosops/store.py`, `tests/test_store.py` |
| **Replayable evaluation** (incident library, answer keys apart, cassettes, tables regenerated from raw) | Ready. This is the part most worth keeping: it makes any future agent change measurable | `make check`, `evidence/` |
| **Guardrail template** | Ready; every value has a written reason | `policy/guardrails.json`, `DECISIONS.md` |

## 3. What is NOT ready, and what closing the gap takes

| gap | why it matters | what it takes |
|---|---|---|
| **No real BOS data.** 44 of 45 incidents are synthetic, written by me from known causes; service names and log formats are guesses (the bos-v1.5 repo was not on this machine). | Accuracy here is not accuracy on production. Real logs are messier. | Export 20-30 real past incidents (alert + the logs/metrics/deploys around it), write answer keys, drop them into `incidents/`+`answers/`. `scripts/capture_incident.py` shows the format. 1-2 days of an on-call's time. |
| **The LLM agent is not good enough.** See results in `evidence/reports/accuracy_table.md` and `WRITEUP.md`: the best recorded variant gets 18/45 (40%) against 42/45 (93%) for the rules baseline (which itself fails the one real incident). | Do not let it triage unattended. A wrong-but-confident hypothesis wastes an on-call's time. | Try a stronger model (a hosted one or a 7B+ local one on a GPU) with the same harness: it is one flag (`--llm gemini` or `--model`). The harness will tell you in an hour whether it closes the gap. |
| **The rules baseline fails the one real incident** (OOM kill on `ollama`: it only looks for the string `finetuned-server`). Its 42/44 on synthetic data is partly my own author effect. | Shows that synthetic accuracy flatters hand-written rules most of all. | More *captured* incidents, written by someone other than the rule author. |
| **Seven of nine runbooks are simulated** (`SimEnv`). Only `restart_service` and `warm_model` touch a real system, and only the local Docker stack. | "Approved and executed" means nothing on BOS until the executor calls BOS's real API. | One executor class per target (ECS/EC2/Compose/Parameter Store), re-using the gate unchanged. `bosops/live.py` is the pattern. |
| **The signing key is a file next to the agent.** | A process that can read `state/approver.key` can forge approvals. | Sign approvals with an identity the agent host cannot read: SSO/chat-ops click, or a separate signer service with the key in a secret store. The gate's checks stay the same. |
| **Audit log is local and tamper-evident only.** | Someone with write access can truncate it. | Ship each entry to an append-only store (S3 Object Lock, CloudWatch with a separate account) as it is written. |
| **Single-incident scope.** No correlation across simultaneous alerts, no memory of past incidents. | Real outages come in clusters. | Out of scope for the bootcamp; design before building. |
| **Latency.** A triage takes 15-60 s on a CPU laptop, with a 1.5B model. | Fine for an on-call helper, not for auto-remediation. | Not needed while a human approves. |
| **One run per variant, temperature 0, n=45.** | Differences smaller than the confidence intervals (about +/-13 points) are noise. | More incidents, repeated runs with different seeds. |
| **The Week 2 stack on this laptop is partly broken**: `bos-finetuned-server`, `bos-prometheus` were created when the project lived one folder higher, so their bind mounts no longer exist; the fine-tuned model's merged weights are not on disk. I recreated only `bos-gateway` (`docker-compose up -d --no-deps gateway`). | Live demo uses `bos-gateway`. | Re-run Week 2's `up.sh` after regenerating the model, or recreate the containers from `week2/serving`. |

## 4. Recommended adoption path (smallest safe step first)

1. **Adopt the gate + runbook format now** for the manual runbooks you already have (restart a service, rotate logs). Even with *no* agent, "propose -> dry run -> signed approval -> verified execute -> audit" is a better process than a shell session.
2. **Replace the simulated executors one at a time** with real ones, starting with the lowest-risk (`rotate_logs`, `warm_model`). Keep `forbidden_envs` containing prod until each has run in staging for a few weeks.
3. **Collect real incidents** as they happen (that is just saving logs + a note on the real cause) and grow the library to 30+.
4. **Re-run the evaluation with a stronger model** and only then let the agent *suggest* (never act) to the on-call. Judge it against the rules baseline and against the on-call's own call.
5. **Do not** turn on auto-approval. The design deliberately has none.

## 5. Where things are

`README.md` (run it) - `DECISIONS.md` (why) - `LEARNINGS.md` (what we took from HolmesGPT/K8sGPT) - `WRITEUP.md` (the week) - `DEMO.md` (10-minute demo) - `evidence/` (all raw results, traces, tables, transcripts).
