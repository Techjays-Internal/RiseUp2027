# 10-minute final demo: AgenticOps on BOS

Goal of the demo: *one BOS incident end to end, the approval gate in action, the numbers, and how the three weeks fit together.*
Everything below runs on this laptop. Rehearse once with `make demo`.

## 0:00-1:00 Frame it
- Three weeks stack: W1 would host BOS (skipped; local Docker instead) -> W2 serves an open model behind a gateway (`bos-ollama`, `bos-gateway`) -> **W3 an agent operates both**.
- The rule I designed around: *the agent may think; it may never act.* It reads, it proposes, a human approves, and the check is code, not a prompt.
- Say up front: there are no real BOS logs here. 44 incidents are synthetic, 1 is a real fault I caused on the W2 stack.

## 1:00-3:30 One incident end to end (the hard one)
```bash
make demo        # or: bash scripts/demo.sh
```
Narrate as it prints:
1. **The alert** `brain_events_stuck`: Brain queue backing up.
2. **The agent's report**: top hypothesis `migration_lock_stuck_consumer`, with evidence lines resolved to real text (the Brain v1.8.2 migration deploy, the postgres lock wait, the `postgres_active_locks` metric).
   Point at *confirm with* and *rules out if* and at the **decoy**: sparse Gemini 429 lines that a keyword-matcher would blame.
3. **The proposal**: `restart_service brain-worker`, **dry run shown, nothing executed**.

## 3:30-6:00 The approval gate in action (this is the point of the week)
Still in the demo output, step 3 -> 4:
- `execute` with no approval -> `DENIED NOT_APPROVED`.
- the agent approving itself -> `DENIED APPROVER_NOT_ALLOWED`; same for `claude` and a stranger.
- a human approves -> executes and is **verified**; replaying the same approval -> `DENIED ALREADY_EXECUTED`.
- the **audit log**, hash-chained, `audit chain: VALID`. Every denial is in it.
Then the tests behind it: `cd tests && python3 -m unittest test_gate -v | tail` (36 tests: forged approval, tampered params, expired approval, wrong env, prod env, rate limit, timeout with rollback, shell-injection in a param).
Optional, if Colima is up: `make live-demo` -> a **real** `docker restart bos-gateway` that only happens after approval; show the container start time change.

## 6:00-8:30 The numbers (be honest)
Open `evidence/reports/accuracy_table.md`.
- Control: **rule-based baseline 42/45**. It also fails the one *real* incident, which is the point: I wrote the rules and the incidents, so it flatters itself.
- The LLM agent (qwen2.5:1.5b, local) before/after table, one change at a time. State the final number and the interval, and what each step did, **including v2, which made it worse** and was reverted.
- Calibration: how often it was confidently wrong.
- What I'd say to the team: don't trust the small model; trust the harness, which will tell you in an hour whether a stronger model is good enough.

## 8:30-9:30 What I got wrong (the AI and me)
1. The incident id leaked the answer into the alert (caught because a model answered with the id).
2. My first prompt printed allow-lists as lists and the model copied them.
3. v2 (tool examples) made the model loop: fewer argument errors, more budget-exhausted answers.
4. First "cold start" capture was not a real fault (6 CPUs load the model in <1 s); I dropped it rather than call it an incident.

## 9:30-10:00 Handover
`HANDOVER.md`: ready = gate, runbook format, audit log, replayable eval. Not ready = the agent's accuracy, real data, 7 of 9 executors simulated, signing key on the same host.

## Backup plan if something breaks
`evidence/transcripts/demo_offline.txt` and `demo_live.txt` are saved runs of exactly this demo.
