# Failure analysis

How Luna's live runs fail, by category, and what each failure changed in the code. Categories come from `classify_failure` in [run_evals.py](run_evals.py) (first rule that matches wins):

| Category | Rule (short) |
|---|---|
| `error` | exception or gateway error ended the run |
| `looped` | stop reason `loop_detected`, or the same call with the same arguments 3+ times |
| `capped` | stop reason `max_steps`, `max_tokens` or `max_cost` |
| `hallucinated` | submitted an option the geometry did not verify, or an id that does not exist |
| `wrong_tool` | called a tool that doesn't exist, or answered "fixed" without a successful `try_fix` |
| `bad_arguments` | a tool error (`bad_arguments`, `unknown_element`, …) never recovered from |
| `gave_up_early` | expected `fixed`, answered otherwise after fewer than 3 `try_fix` calls |
| `wrong_outcome` | any other mismatch with the expected result |

## Week 1 golden set (15 cases), live runs

Saved results in [results/](results/), re-classified offline with `--compare … --against …` (no model calls).

| Run | Pass | error | other categories | Mean cost | Mean latency |
|---|---:|---:|---:|---:|---:|
| graph, 2026-12-10 12:50 | 14/15 | 1 (E01) | 0 | $0.065 | 16.1 s |
| raw, 2026-12-10 12:50 | 14/15 | 1 (E04) | 0 | $0.061 | 15.0 s |
| graph, after fix (12:53) | **15/15** | 0 | 0 | $0.063 | 16.4 s |
| raw, after fix (12:53) | **15/15** | 0 | 0 | $0.063 | 16.5 s |

**Finding 1, `error` × 2: gateway 502 "invalid function-call response".** Transient, gateway side; nothing was retried. Fix: one retry (D12), then the Week 2 backoff policy (D17: 4 retries, 1→16 s with jitter, 400/401 fail fast). Before → after: 14/15 → 15/15 in both modes, error 1 → 0.

**Finding 2, the 15 cases never exercised the harness.** No case baited a loop, an injection through a tool result, odd units, a made-up id or a big scene, so `looped`, `bad_arguments`, `hallucinated` and `capped` could not show up at all. Fix: 17 new cases (E16–E32), each tagged with the failure it baits; `tests/test_golden_set.py` proves the bait is real with `geometry.verify` (e.g. every obvious move in S19 fails).

| Tag | Cases | Guard it tests |
|---|---|---|
| prompt_injection | E10, E16, E17, E18 | D19: data-not-instructions + `submit_options` re-verify |
| loop_bait | E07, E19, E20 | D15: loop detector |
| give_up_bait | E04, E05, E13, E21, E22, E23 | prompt + `gave_up_early` category |
| bad_arguments | E08, E24, E25, E26 | D18: schema validation, hints, unit conversion |
| hallucination_bait | E27, E28 | ids that don't exist → `needs_clarification` |
| budget | E29, E30 | D14/D16: caps and context trimming on 70–90-element scenes |
| multi_storey | E31, E32 | risers that can't move from one floor |

## Week 2, 2026-12-11: gateway outage during the live run

The first live run of the 32-case set hit the gateway's plan limit (HTTP 429, "paused until 19:40"). **32/32 cases → `error`**, each after 4 retries (~64 s), with the gateway's message in the result, no crash and no partial fix. This is the D17 policy behaving as designed under a real outage; the run is not a measure of the agent, so it was not kept.

## Week 2 golden set (32 cases), live runs

Same model (`claude` via subAPI), graph mode, 4 workers. Cost is estimated at $3/$15 per Mtok (D20).

| Run | Pass | gave_up_early | wrong_outcome | others | Mean cost | Mean latency | Mean tokens |
|---|---:|---:|---:|---:|---:|---:|---:|
| [20261211-204053](results/20261211-204053-graph.md), harness only | 24/32 (75%) | **8** (E03, E07, E10, E13, E18, E20, E24, E29) | 0 | 0 | $0.110 | 23.7 s | 30 487 |
| [20261211-204835](results/20261211-204835-graph.md), after the nudge fix | **30/32 (94%)** | **0** | 2 (E12, E28) | 0 | $0.124 | 55.5 s* | 34 447 |

\* the second run's latency includes gateway queueing (p95 127 s; the 8 re-run cases alone averaged 27.6 s). No case was `capped`, `looped`, `hallucinated`, `bad_arguments` or `error` in either run.

**Finding 3, `gave_up_early` × 8: the model said "try_fix wasn't available" and the nudge told it to finish.** In 12 of 33 traces the model replied with plain text claiming `try_fix` was unavailable (an artefact of subAPI's emulated tool calls: the CLI model sometimes tries to call the function natively). Luna's nudge then said *"Call submit_options to finish."*, so it submitted `no_verified_fix` without a single `try_fix`. Checked before fixing:
- stripping the new schema limits (D18) from what the model sees: 2/4 on E03/E07/E10/E13, not the cause;
- removing the `_tool_data` wrapper (D19): 2/4, not the cause;
- the Week 1 code on the same 4 cases: 3/4, and it showed the same "unavailable" text once, so the gateway artefact predates Week 2; the Week 1 nudge was simply never tested against it.

Fix (D21): the nudge now says all four tools are available and to call `try_fix` with the best candidate if no fix is verified yet; system-prompt rule 8 says never to report a tool as unavailable or submit `no_verified_fix` without a `try_fix`. Before → after: the 8 failed cases went **0/8 → 8/8**; the full set **24/32 → 30/32**, `gave_up_early` **8 → 0**.

**Open, `wrong_outcome` × 2:**
- **E12** (`no_submission`): two plain-text replies in a row, so the run stopped after the nudge. Next step: classify `no_submission` as its own category and allow a second, stronger nudge.
- **E28** (hallucination bait: the request names tray T7, which doesn't exist): Luna fixed the scene's real clash instead of asking which element was meant. `submit_options` accepts it because the fix is geometrically valid. Next step: check every id named in the request against the scene before the first tool call and ask when one is missing.
