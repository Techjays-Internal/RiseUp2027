# Week 2 implementation plan: Harness (Dec 7 to Dec 11)

Branch: `week2-harness` (off `week1-setup`). This file is a working plan: keep it untracked, do not commit it.

Goal by Friday 6 PM IST: the agent survives hostile input, stays inside a budget, cannot be talked out of a verdict by log text, needs human approval for remediation, and every run reports cost.

This document details **Monday** (find where it breaks) and outlines Tuesday to Friday so the Monday work leaves the right hooks.

## What Week 1 already covers (verified in code)

| Plan item | Where | State |
|---|---|---|
| Per-step tokens, latency, cost in the trace | `agent/pai_engine.py:72` (`model_call`), `agent/loop.py:92` | Done for both engines. `tool_call` events carry `latency_ms`, `error`, `result_chars`. |
| Tool errors the model can act on | `agent/tools.py:92-110`, `:162` | Done: `{error, hint}`, unknown tool, bad JSON, invalid argument, limit check. |
| Structured filters, 50-row cap | `agent/tools.py` | Done. |
| Step cap with partial report | `pai_engine._partial_report`, loop | Done (cap is 20; the plan says 25, decide Thursday). |
| One retry on dropped connection | `pai_engine.py:142` | Done. |

Monday therefore does not need to build trace cost fields. It needs to **verify** them and fill the gaps below.

## Monday items

1. Show and tell (5 min, Week 1 plus one surprise). The owner does this.
2. Review the Week 1 score and lead feedback, note the top 3 issues. Needs the latest evaluation report pasted in; write the three issues at the top of `docs/week2-notes.md` (untracked).
3. **Run the golden set and tag each failure.** New work: section A.
4. **Per-step tokens, latency and cost in the trace.** Already done; section B verifies it and closes two small gaps.

### A. Failure tagging

The plan's seven tags: wrong tool, bad arguments, gave up early, looped, hallucinated evidence, missed campaign, false alarm.

**New file `evals/tagging.py`** with `tag_failures(result: dict, key: dict, events: list[dict]) -> list[str]`. It reads the graded result (from `evals/graders/code.py`, which already returns `failed` check names), the answer key, and the run's trace events. Rules:

| Tag | Rule (automatic) |
|---|---|
| `hallucinated_evidence` | `evidence_grounded` check failed, or the trace has a rejected report (`report_submit` with `accepted: false` in the raw loop; see gap 2 below for Pydantic AI). |
| `missed_campaign` | key has attacks and any of `ip_recall`, `attack_type`, `campaigns_separate` failed, or verdict is `benign`/`unclear` where the key expects `attack`. |
| `false_alarm` | key has no attacks and any of `no_false_campaigns`, `no_blocks_on_benign` failed, or verdict is `attack`. |
| `looped` | the same `(tool, arguments)` appears 3 or more times in `tool_call` events. |
| `gave_up_early` | `stop_reason` is not a submitted report, or the report is `incomplete`, or the model submitted fewer than 2 tool calls on a key with attacks. |
| `bad_arguments` | 2 or more `tool_call` events with `error: true` whose result preview starts with an argument error (`invalid argument`, `not valid JSON`, `limit must be`). |
| `wrong_tool` | **heuristic only**: a `tool_call` error `unknown tool`, or an attack key where `match_signatures` and `log_stats` were never called. Flag as `wrong_tool?` so a human confirms. |

A case can carry several tags. A passing case gets `[]`. Tags are written into each result in `evals/results/*.json` (`"tags": [...]`), and `run_evals.py` prints a one-line summary table at the end: tag, count, cases.

Trace lookup: `run_case` already returns `"trace": "<relative path>"`; `tagging` reads that JSONL. For a crash (`"failed": ["crash"]`) there may be no trace; tag `gave_up_early` and keep the error text.

**Tests** (`tests/test_tagging.py`, no API key): build small synthetic `result`/`key`/`events` triples for each tag, plus a passing case yielding `[]`, a looped case (3 identical calls), and a crash result. Also one test that runs the fake model over the golden set and asserts every tag list is empty.

**Run:** after the tagger exists, run the golden set on the real model (`anthropic/claude-haiku-5-5`, 3 repeated runs, about $0.07 each) and write the outcome to `docs/week2-notes.md`: pass rate per run, every non-empty tag, and for each failing case one sentence on the cause. With 13/13 on dev there may be few or no real failures. If so, say that plainly and add two stress runs that are likely to expose tags: (a) `--engine raw`, (b) a smaller step cap (`--max-steps 4`) to confirm `gave_up_early` fires. These are experiments, not committed results.

### B. Trace cost and latency: verify and close gaps

1. **Check** a fresh real-model trace has, per `model_call`: `input_tokens`, `output_tokens`, `cost_usd`, `latency_ms`; per `tool_call`: `latency_ms`. (Confirmed in the last trace: yes.)
2. **Gap 1 (dropped): cost can be null.** Checked on Monday: haiku, sonnet and opus all returned costs, so the price-table fallback is not needed. Only unknown or local models return `None`. The text below is kept for the record.
   Original idea: `_cost(resp)` returns `None` when no price data exists (the CLI prints `n/a`). Add a small price table fallback for the models the project actually uses (haiku, sonnet, opus) in `agent/pricing.py` and a test; keep `None` for unknown models. This is needed for Thursday's cost cap.
3. **Gap 2, Pydantic AI does not log report rejections.** The raw loop logs `report_submit accepted=false`; the Pydantic AI hook only logs model and tool calls. Add a `report_rejected` event from the `output_validator` path in `pai_engine.py` so `hallucinated_evidence` can be tagged on the default engine. Test with the existing fake model that returns a bad evidence ID.
4. **Add `cost_usd` and per-call totals to the `run_end` event** if missing for the raw loop (the Pydantic AI one has it). Test: both engines emit the same `run_end` keys (`engine` field already differs).

## Tuesday to Friday outline (detailed plans written on the day)

| Day | Deliverable | Hooks Monday leaves |
|---|---|---|
| Tue | Input validation on every tool, read-only DuckDB, tool timeouts and backoff, hand tests (killed tool, malformed rows, empty result) | `bad_arguments` tag counts schema failures; fake model can script them. |
| Wed | `lookup_attack_pattern`, 512-char payload cap, context summarising near 60%, `state/campaigns.json`, loop detection (3 identical calls stops the run) | The `looped` tagger rule and the trace events define "identical call" once; reuse that helper in the engine instead of writing it twice. |
| Thu | Cost cap, `propose_block` and `pending_actions.json`, action policy, `<untrusted_log_data>` tags, prompt-injection test, golden set to 25+, `watch` stretch | Pricing table (B2) makes the cost cap work. Regression cases come from Monday's tagged failures plus the two Week 1 real-run failures (ZAP-probe benign window, "suspected campaign" on a clean window). |
| Fri | Harness diagram in README, average cost and latency across the set, DECISIONS, `bootcamp-submit` | The tag summary table is the "where it fails" evidence for the write-up. |

## Order of work and checks

1. Write the tagger tests first (red), then `evals/tagging.py` (green).
2. Wire tags into `run_evals.py` and print the summary.
3. B2 pricing fallback with tests, then B3 `report_rejected` with tests, then B4.
4. Run `pytest -q` and `ruff check --select E9,F,B --ignore B008`; both must be clean (93 tests pass today).
5. Real-model golden run, three times, then write `docs/week2-notes.md`.
6. Local code review of the full diff before any PR (project rule). Then commit on `week2-harness` and push to `amalkumars/sherlog`; no PR is opened without the owner's say-so.

## Risks and decisions to confirm

- 13/13 on a tuned dev set means few natural failures. The tagger will be proven by synthetic tests, so do not oversell it as "found N bugs".
- Step cap: plan says 25, code says 20. Keep 20 unless a Monday run shows it truncating real work; record the choice in DECISIONS on Friday.
- The tag `wrong_tool` is a heuristic and is marked `?` until a human checks it.
- Cost fallback prices must be labelled as list prices at the time of writing and could drift.

## Not in Monday scope

Tool validation, timeouts, campaign memory, loop-stopping, cost cap, `propose_block`, untrusted tags and injection test are Tuesday to Thursday.


## Status at end of Monday

Done: tagger (`evals/tagging.py`, 14 tests), runner wiring and tag summary, `report_rejected` event for Pydantic AI (test added), real-model runs recorded in `docs/week2-notes.md`. 108 tests pass, lint clean. Dropped: price fallback (B2). Show and tell and the Week 1 score review were done by the owner. Monday is complete.
