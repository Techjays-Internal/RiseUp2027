---
tags:
  - rise-up-2027
  - standup-copilot
  - project-doc
source: "docs/superpowers/specs/2026-12-01-demo-ui-design.md"
updated: 2026-12-11
---

> [!info] Mirrored from `docs/superpowers/specs/2026-12-01-demo-ui-design.md` — edit the source file, not this copy.
> Back to [[Project-Docs|Project Docs]] · [[Rise-Up-2027-Index|Rise Up 2027 Index]]

# Standup Copilot — Demo UI (short design)

- **Date:** 2026-12-01 · **Status:** approved by the user
- **Parent spec:** `2026-12-01-standup-copilot-week1-design.md` (its §2 non-goal "any UI beyond the CLI" is superseded for this demo UI only)

## Intent
The user wants to run the Saturday show-and-tell without typing commands: click through four steps.
1. Day-1 standup → extracted items.
2. Tracker view.
3. Day-2 standup → the agent resolves yesterday's blocker and updates a repeated task instead of duplicating it. This is the "why an agent" moment.
4. Eval results and one run's step-by-step trace.

## Goals / non-goals / anti-goals
- **Goals:**
  - One local web page with four tabs, matching the four steps.
  - Prefilled demo transcripts.
  - Engine picker (`raw` / `langgraph`, default `langgraph`).
  - A visible spinner during 10–100 s runs.
  - A reset button for the demo tracker.
  - The latest saved eval results shown instantly, with an optional re-run.
  - A trace viewer.
- **Non-goals:** auth, deployment/hosting, multi-user, accept/reject feedback (Week 2), editing tracker rows by hand, styling beyond Streamlit defaults.
- **Anti-goals:**
  - Business logic in the UI. The UI only calls presentation/di builders and domain use cases.
  - The demo touching eval data or `data_store/` eval dbs.
  - A run that freezes the page with no feedback.
  - Real names or data in the demo transcripts.

## Constraints
- Clean Architecture: the UI lives in `standup_copilot/presentation/web.py`. It imports `presentation.di` and domain only, never `standup_copilot.data`. `tests/test_architecture.py` is extended accordingly, and `streamlit` is forbidden in domain and data.
- SubAPI quirks unchanged: runs are slow, and must be called in-process (foreground) with no background threads that outlive the request.
- Dependency: `streamlit` pinned in `requirements.txt` (exact version, `.venv` only).

## Approaches
| Option | Trade-off |
|---|---|
| **Streamlit app** ✅ (Claude's call; user approved the design) | Pure Python, fastest to build, tabs/spinner/tables built in, `streamlit run` one command. Less control over look. |
| FastAPI + HTML page | More code (routes, templates, JS for progress) for the same demo. |
| Gradio | Geared to single input→output demos; multi-tab tracker/eval views are clumsier. |

## Design
- **Start:** `.venv/bin/streamlit run standup_copilot/presentation/web.py`, documented in the README.
- **Tab 1 "Day-1 standup":**
  - Transcript text area prefilled from `demo/day1.txt`, date input (default 2026-12-01), engine select, Run button.
  - While running, a spinner.
  - The result shows: the items table (type, summary, owner, due date, status, tracker id), the writes summary (inserted/updated/resolved ids), run stats (model calls, tokens, latency), and the trace file path.
  - `error:` results are shown as an error box.
- **Tab 2 "Tracker":** a table of all items in the demo db (id, type, summary, owner, due, state), an open-only toggle, and a "Reset demo tracker" button that deletes `data_store/demo.db`.
- **Tab 3 "Day-2 standup":** same as Tab 1 with `demo/day2.txt` and date 2026-12-02, run against the same demo db. Rows that are `update`/`resolved` are highlighted, so the reconciliation is visible.
- **Tab 4 "Evals & trace":**
  - Loads the newest `evals/results/*.json` per engine. Shows the pass/fail/error summary line, then a per-case table: case, verdict, matched/expected, first reason.
  - A case picker shows that case's trace (from `trace_location`) as a step table: kind, name, tokens, latency, error, with expandable input/output.
  - An optional "Re-run evals" button with a warning that it takes 10–20 min.
- **Demo data:** `demo/day1.txt` and `demo/day2.txt`, a synthetic Larkspur pair, plus `demo/README.md`.
  - **Day 1** creates at least: a blocker, an action with an owner and date, an action with an unknown owner, and a decision.
  - **Day 2** resolves the day-1 blocker, repeats one action with a changed due date (→ `update`), and adds one new item.
  - The demo db is `data_store/demo.db` (gitignored).
- **Testability:** keep the page thin. Put helpers in a small `presentation/web_helpers.py` (pure functions: load the latest results per engine, read a trace JSONL into rows, format a RunResult into table rows). Unit-test the helpers. Smoke-test the app with Streamlit's `AppTest` using a fake engine: no network.

## Left to the builder
Exact widget layout/labels, highlight style, and how much of each trace field to show inline vs in an expander.
