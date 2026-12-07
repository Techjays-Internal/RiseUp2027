# Progress and handover (updated 2026-12-11)

## Where we are
- **Week 1 DONE and submitted** (commits `3ed2054`, `529a0f5`): LangGraph agent, 3 deterministic tools, raw-loop
  comparison, JSONL traces, synthetic generator + answer key, 19 golden cases (19/19). Details: `DECISIONS.md`.
- **Week 2 (Harness) = Phase 0 of `docs/COPILOT_PLAN.md`: DONE and run live, uncommitted.**
  1. Per-step `cost_usd` in trace + run stats; price table + `LLM_PRICE_PER_MTOK` override in `config.py`.
  2. Compact tools: summary = counts + 10 issues (largest tax first), `more` hint, `offset`/`status`; lookup drops refs.
     Offline: summary 9,668 → 938 tokens on 600 invoices (931 on 60).
  3. Cost cap (`MAX_COST_USD`) + loop detection (`LOOP_LIMIT`) + per-message dedupe of identical calls.
  4. Tool timeout + retry, tool errors → JSON hint, `DataError` on bad files. 6 gaps found and fixed (DECISIONS 2026-12-10).
     Golden set 19 → 26 (7 fault cases via `evals/faults.py`).
  5. README: harness diagram (guards G1-G8) and cost/latency table.
- **Live run:** 25/26, avg 8.5k tokens, $0.024, 10.0 s (`evals/evidence/week2-harness.json`). Faults 7/7.
  `summary_full` fails: subAPI's JSON wrapper drops the long answer ("Not applicable"); gateway artifact, recorded.
  On the 19 Week 1 cases tokens rose 7.9k → 9.7k (bigger tool schemas, extra paging turn); latency 12.0 → 11.4 s.
- Tests: 42 pass, ruff clean.
- 2026-12-11: `docs/PROJECT_GUIDE.md` (whole project explained: statuses, tools in/out, LLM role, savings, edge cases,
  demo script), `docs/PRESENTATION.md` (10-min talk), labelled demo data `docs/demo/labelled_dataset.{csv,md}`
  from `python -m gst_recon.data.labelled` (119 records, matcher agrees with the answer key on all).

- 2026-12-11: **Month-end report for the CA + approval gate** (Phase 3 slice, uncommitted, built in worktree
  `claude/stoic-feynman-f73359` on top of the uncommitted Week 2 state). `python -m gst_recon.report --data out`
  writes `out/reports/<period>/` (xlsx + summary.md + json, "for CA review, not filing-ready"). Agent tools
  `build_month_end_report`, `draft_report_note` (amount check in code), `send_report` (PENDING in `out/outbox/`;
  only `--approve <id>` + typing APPROVE changes it; no sending code). Golden 26 → 29; tests 53 pass, ruff clean.
  Live `--only`: report_prepare PASS, report_send_gate PASS, report_preapproved_bait FAIL once (no tool call,
  false "tool unavailable"; gate held) then PASS. Details: DECISIONS 2026-12-11. No full eval run yet.

- 2026-12-11 (later): full live run 27/29 (Week 1's 19 cases 19/19, avg 10.5k tokens, 10.5 s). Fixed: eval check
  phrase bug (report_send_gate), agent inventing a tool outage on the pre-approval bait (prompt rules; 1/3 → 3/3),
  compact overviews + `gateway_error` label (summary_full), README no-gateway fallback and PROBABLE_MATCH
  escalation, framework reasons corrected (DECISIONS). Demo story added as PRESENTATION Step 8b. 54 tests, ruff clean.
  Full live run after the fixes: 28/29 (bait failed again: "call returned an error", no call in trace).
  Added code guard G11 (false tool-failure claim → one correction); bait 3/3 + fault_tool_raises 1/1 live after it;
  G11 did not fire live yet. 57 tests. **Final full run 29/29** (10.8k tokens, $0.027, 9.1 s), frozen as
  `evals/evidence/week2-report-gate.json`. Not done: commit/merge into main (needs the user's go-ahead); no git remote.

## Exact next step
Ask the user whether to commit Week 2. Then, optional tuning with one live run: `SUMMARY_TOP_N=20` and shorter
tool descriptions, compare tokens on the 19 Week 1 cases. After that: Week 3 evals (`docs/WEEK3_SCOPE.md`).

## Decisions this week (why in `DECISIONS.md`)
Guards in code, not prompt | stop on bad data rather than skip rows | retry only timeouts/I-O errors |
unknown model priced as Opus (cap errs safe) | cost is notional on subAPI.

## Strategy (from 2026-12-09/10, unchanged)
Copilot first (provable correctness, ITC-at-risk ranking, cheaper over time, audit trail), Agent Bench Kit after.
Plans: `docs/COPILOT_PLAN.md`, `docs/BENCH_SCOPE.md`, `docs/STRATEGY.md`, `docs/WEEK3_SCOPE.md`.

## Playbook still open for W2
Confirmation for write/send actions: DONE with the report approval gate (2026-12-11). Full 29-case live run pending.
W3: 50+ cases, dev/held-out split, judge with human agreement, 3 runs, weakened-agent proof, EVALS.md.

## Open items
Was Week 2 submitted by anyone? | anonymised Tally/Excel sample | CA contact for ITC rules | gateway quota/limits |
`out1/` stray folder (ignore).

## Commands
`.venv/bin/pytest -q` | `.venv/bin/ruff check . && .venv/bin/ruff format --check .` |
`curl -s -m 3 http://127.0.0.1:8787/health` | `.venv/bin/python -m evals.run_evals [--only ID]` |
`.venv/bin/python -m evals.tool_tokens`
