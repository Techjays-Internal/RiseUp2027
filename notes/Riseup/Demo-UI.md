---
tags:
  - rise-up-2027
  - standup-copilot
  - demo
  - ui
created: 2026-12-01
updated: 2026-12-01
---
# Demo UI (Streamlit)

> Back to [[Rise-Up-2027-Index|Rise Up 2027 Index]] · Project: [[Standup-Copilot-Project-Plan|Standup Copilot]]

A local web page for the Saturday show-and-tell. It is a second presentation entry point next to the CLI.

**Start:** `.venv/bin/streamlit run standup_copilot/presentation/web.py`

## The four tabs
1. **Day-1 standup:** prefilled `demo/day1.txt` (2026-12-01). The Run button shows a spinner while the run takes 10–100 s. Then you get the items table, the tracker writes, the run stats and the trace file path.
2. **Tracker:** every row in `data_store/demo.db`, with an open-only toggle and a **Reset demo tracker** button.
3. **Day-2 standup:** `demo/day2.txt` (2026-12-02). Rows with status `update` or `resolved` are highlighted.
4. **Evals & trace:** the latest saved results per engine, a per-case table and a step-by-step trace viewer. "Re-run evals" sits behind a warning and a checkbox, because it takes 10–20 min.

## Design notes
- The page only calls the `presentation/di` builders and domain use cases. Its formatting lives in pure helpers (`web_helpers.py`). The architecture guard forbids `streamlit` in domain and data, and any data-layer import in the web files.
- Env overrides `STANDUP_DEMO_DB`, `STANDUP_DEMO_DIR`, `STANDUP_RESULTS_DIR` and `STANDUP_CASES_DIR` let the `AppTest` smoke tests run in a tmp dir with a fake engine.
- The eval results writer moved to `presentation/eval_results.py`, so the CLI and the page share it.

## Live check (langgraph)
- **Day 2:** blocker resolved, the CSV export action updated (new due date), one new item, no duplicate rows.
- **Day 1:** the first wording made the unowned task a `risk`. That is the same type issue as eval cases c02/c09 (see [[Eval-Baseline-Stage-3|Eval Baseline (Stage 3)]]). After rewording the transcript, all four planned items came out.
- **Variance:** the model may add one small extra item on day 2. The presenter checklist in `demo/README.md` warns about it.
