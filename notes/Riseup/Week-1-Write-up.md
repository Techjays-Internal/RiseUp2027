---
tags:
  - rise-up-2027
  - standup-copilot
  - write-up
created: 2026-12-01
updated: 2026-12-01
---

# Week 1 Write-up — Standup Copilot

> Back to [[Rise-Up-2027-Index|Rise Up 2027 Index]] · [[Work-Log]]

- **Name:**
- **Team:**
- **Track:**
- **Week:** 1 (Agentic Frameworks)
- **Topic / blip:** Standup Copilot: an agent that turns a standup transcript into tracked actions, blockers, decisions and risks, and reconciles them with yesterday's tracker.

---

## What I tried

- An agent that reads a standup transcript and outputs structured JSON (actions, blockers, decisions, risks, each with owner, due date and a verbatim source quote), then writes it to a SQLite tracker. It has to call tools mid-task: search the tracker so a repeated item becomes an `update` or `resolved` (not a duplicate), and resolve relative dates ("by Friday") against the meeting date.
- Built it twice behind one `AgentEngine` interface: a hand-rolled loop (`raw`, the baseline) and LangGraph (`langgraph`, my framework choice), after a timed spike of LangGraph vs the OpenAI Agents SDK vs the raw loop. Clean Architecture (domain / data / presentation), so the two engines share tools, prompt, validator and tests.
- A 13-case labelled eval suite (labels committed before any live run), and a Streamlit demo UI next to the CLI.

## What worked

- **Both engines work end to end** through the local SubAPI gateway. Checked by a shared engine contract suite (runs 3×: raw native, raw text, langgraph), 287 offline tests, live runs on 5 examples per engine, and a fresh-clone check (clean install, 287 passed, live example 6/6).
- **Evals found the one real weakness and showed the fix.** Baseline: raw 12/13, langgraph 12/13, 0 errors. The only failure category: unowned work ("somebody should look into…") typed `blocker` instead of `action`. Root cause: the prompt defined an action as a task that "has an owner and a due_date". One prompt change (unowned work is still an action with owner `unknown`; sharper blocker/risk definitions), with a unit test first. After: **13/13 on both engines, on two full runs each**, no regressions, 0 extras.
- **Reconciliation held from the start:** resolving and updating seeded items by id, no duplicate inserts, picking the right one of two similar blockers, owner reassignment. Owners and dates were never guessed.
- How I checked: `python -m standup_copilot eval --engine raw|langgraph`, results saved as JSON in `evals/results/`; before/after table in `DECISIONS.md`.

## What I'd reuse

- **The `AgentEngine` interface + one shared contract test suite** with a scripted fake model. It made the framework comparison fair (same tools, prompt, validator) and caught parity gaps offline.
- **The eval case format:** `transcript.txt` + `expected.json` with value lists for genuinely ambiguous labels (e.g. a decision owner can be `unknown` or the announcer), `optional_items`, `max_extra_items`, and an exact `tracker_after` check that catches duplicate inserts. Labels committed before the first live run.
- **Validate in code, not by trust:** every tool argument is validated, every `source_quote` must be an exact substring of the transcript, and tracker ids are checked before any write.
- **One JSONL trace per run** (model calls, tool calls, tokens, latency), linked from each eval result, plus a trace viewer in the demo UI.

## What I'd warn others about

- **SubAPI message shape:** echoing the SDK's assistant message back on the next turn gives `400 Only text message content is supported.` Send the assistant turn as a minimal dict (`role`, `content: ""`, `tool_calls` with `id`, `type`, `function.name`, `function.arguments`), and don't send `temperature` / `max_tokens`.
- **Run live calls in the foreground.** Runs started as background jobs failed with `504 provider_timeout`; every foreground run succeeded. Cause not confirmed (slow seeded calls near the 120 s gateway limit, or the host sleeping mid-call).
- **Spike line counts lie until parity.** The LangGraph spike looked shorter than the raw loop, but it passed only happy paths. Closing the failure-path gaps (malformed responses, echoing invalid tool calls, non-object JSON args, `max_steps` as a model-call counter) took it from 153 to 228 lines, close to the raw loop's 258. Compare engines at parity, on the same contract tests, not on demo runs.
- **One eval run can't rank two engines.** The baseline failure flipped between engines (raw failed one case, langgraph another). Run the suite more than once before claiming a difference, and expect a small suite to saturate fast.
- **A prompt definition can quietly forbid the right answer.** "An action has an owner" made the model refuse to call ownerless work an action. Read your type definitions as the model would.

## Where is the documentation / Repo

- Repo: `README.md` (setup, engines, evals, demo) and `DECISIONS.md` (framework spike table and choice, eval baseline, before/after table, fresh-clone check, reflection). Raw eval results: `evals/results/`.

## What I'll demo

- The Streamlit page (`.venv/bin/streamlit run standup_copilot/presentation/web.py`): day-1 standup → tracker → day-2 standup, where the agent resolves yesterday's blocker and updates a slipped action instead of adding duplicates → the 13/13 eval results and a step-by-step trace. CLI fallback in the README.

Related: [[Framework-Spike-Results]] · [[Eval-Baseline-Stage-3]] · [[Demo-UI]] · [[Standup-Copilot-Project-Plan]]
