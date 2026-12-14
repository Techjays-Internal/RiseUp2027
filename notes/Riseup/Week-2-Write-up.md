---
tags:
  - rise-up-2027
  - standup-copilot
  - write-up
  - harness
created: 2026-12-10
updated: 2026-12-10
---

# Week 2 Write-up — Standup Copilot

> Back to [[Rise-Up-2027-Index|Rise Up 2027 Index]] · [[Work-Log]] · [[Week-1-Write-up|Week 1]]

- **Name:**
- **Team:**
- **Track:**
- **Week:** 2 (Harness)
- **Topic / blip:** Standup Copilot, hardened. Every agent run is costed, capped, retried on outages and fully traced. The agent can't close your work without your OK. Plus two new agents that use the same harness: Ask (cited research across past standups) and a pre-standup brief.

---

## What I tried

- **Find where it breaks first.** I grew the golden set from 22 to **26 cases**, adding four held-out cases aimed at harness risks: prompt injection inside a transcript, a long meeting full of small talk, rephrased existing items (must update, not duplicate), and relative dates on a Friday. Then I ran all of it live.
- **Harden the runtime around the model:**
  - per-step cost in every trace, and a per-run cost cap;
  - retries with backoff on model outages only;
  - tool arguments validated before they run;
  - tool failures returned to the model as JSON;
  - loop detection and context compaction for the research agent;
  - a citation guard;
  - prompt-injection cases in the evals.
- **Confirm before writes.** The agent now *proposes* closing an item ("agent says done", with the quote) instead of closing it. You confirm or reject on the Today tab. Every answer and every manual edit is logged as feedback for Week 3.

## What worked

- **26/26 golden cases pass** on LangGraph: extraction 13/13, held-out 5/5, research 8/8. Averages: **$0.058 and 12.3 s per run**; $1.50 for the whole set at list price.
- The one failure on the first run was the most useful result of the week. `h05` (relative dates) failed because the **tool** returned "unknown" for "end of day Monday" and "a week from today". The model refused to guess, which is the right behaviour. I fixed the tool, not the prompt, and added 18 tests.
- **Chaos tests** in the shared engine contract kill a tool mid-run and garble another; the raw (native and text) and LangGraph engines all recover and submit. Retry, cost-cap and confirm-before-close behaviour is covered by tests: 958 in total.
- **On real meetings**, the Trust tab shows the guards working: over 169 traced runs, 17 bad outputs were caught (3 invented quotes, 14 rule violations), 91% were accepted on the first try, and the 2 runs that gave up saved nothing.

## What I'd reuse

- **`with_backoff`**: one traced retry helper that retries only outages (classified by `is_outage`) and fails fast on real errors. Every retry shows up in the trace.
- **Cost in the tracer, cap in the loop.** Price tokens where they're logged and check `budget_error` after each model call. Then every engine gets the cap without copying any logic.
- **"Propose, don't close."** For any agent write that hides data, store the proposal plus the evidence quote, and let a human confirm. Log each answer: it becomes free eval labels.
- **The engine contract test.** One suite run against every engine, now including a dead tool and garbled tool output.

## What I'd warn others about

- **A tool that says "unknown" looks like a model failure in your evals.** Read the trace before you touch the prompt: the fix was in the date parser.
- **SDK retries are invisible.** `max_retries` in the OpenAI SDK retries silently. Write your own helper so retries show up in the trace and the cost.
- **Disconnecting an account must not close its unfinished work.** Our ledger marked pending emails "done" on disconnect, so after reconnecting, new meetings were silently skipped. Forget them instead.
- **Isolate every local file in tests.** A new feedback log was written to the real `data_store/` by old tests until a test-wide fixture pointed it at a temp dir.
- **Held-out cases stop being held out once you fix against them.** I say so in the README.

## Where is the documentation / Repo

- `README.md` → "Harness (Week 2)": the diagram, each guard, and the golden-set table.
- `DECISIONS.md` → "2026-12-10 — Week 2 harness".
- Results: `evals/results/` (extraction, `holdout/`, `research/`).

## What I'll demo

- **Today tab:** your projects, worst first, with a health score; "Done? Waiting for your OK" with the agent's quote → confirm or reject.
- **Trust tab:** eval scores, the guards, what they caught on real meetings, and cost per agent.
- **A trace:** a run that retried a gateway timeout and recovered, with cost per step.
