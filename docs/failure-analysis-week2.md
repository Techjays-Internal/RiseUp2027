# Failure analysis, Week 2

Written Thu 10 Dec 2026 against `dev` at `3df3ae7`. Every `path:line` below points at that
commit. Each failure found so far is sorted into one category, with the evidence and the Week 2
work item (`W2-NN`) that fixes it.

## Sources

1. The 15-case golden set with the scripted model on both engines
   (`python -m evals.run_evals --engine raw` and `--engine graph`). 14 of 15 pass on each;
   `c03-may-heat-lead1` fails `not_worse`.
2. A 29-case probe built during the Week 2 audit (not committed). 26 of 29 passed, and the
   e01 case crashed with `KeyError: 'recent'`. Its cases go into the golden set in W2-03, W2-14
   and W2-15.
3. The 23 real-model traces in `runs/` (`grep -l '"model": "subapi' runs/*.jsonl | wc -l`).
   `runs/` is gitignored, so these files exist only on the machine that made them. The demo
   traces in `docs/` are committed copies of the same kind of run.
4. Reading the code.

## Failures by category

| Category | Seen | Evidence | Cause | Fix |
|---|---|---|---|---|
| Wrong tool | 0 | Every tool call in the 23 real-model traces names one of the three tools (24 `get_forecast`, 19 `get_past_errors`, 19 `find_similar_days`). | - | An unknown tool name gets an error that lists the valid names (W2-05). |
| Bad arguments | 0 seen, 2 latent | `fromisoformat` also accepts "20261120" and week dates such as "2026-W47-5" (agent/tools.py:78-81). A call is counted before its arguments are checked (agent/tools.py:297). | Lenient date parsing; counting order. | Date pattern and range table checked before the tool runs; count after the check (W2-05). |
| Gave up early | 2 runs | runs/20261205-074927-6ec794.jsonl and runs/20261205-075020-8e1c37.jsonl end with "subAPI error 502 provider_error: claude CLI failed. Run npm run doctor; check model access and CLI compatibility." after zero model calls. They came 53 s apart (07:49:27 and 07:50:20); the next real-model run that worked started at 07:57:10. | One request with no retry (agent/llm.py:217-280). The gateway's CLI failed twice within a minute, so one retry may not have recovered these runs. | One retry on 429, 502 and 503, honouring Retry-After up to 30 s (W2-04); if the retry fails too, the run still stops cleanly with the reason. |
| Looped | 0 seen, latent | No repeated identical call in the 23 traces. Audit probe: a fake model repeating one call made 300 identical calls inside 6 turns. Only `MAX_TURNS = 6` limits a run (agent/core.py:27, 188). | No tool-call cap and no repeat check. | Tool-call cap of 20, an error on a repeated call, a loop stop (W2-12). |
| Hallucinated (wrong day) | 1 in probe, 1 fixed earlier | Probe case t01 (planned golden case a05, W2-14): "20/11/2026" asked on 2026-11-18 was answered for 2026-11-19, because the scripted date reader falls back to tomorrow (agent/llm.py:459). The weekend mix-up (docs/demo-subapi-weekend-trace.txt) was fixed in 99a10a2 and 617cfc1 (5 Dec). | DD/MM/YYYY dates are not read. | agent/dates.py adds the ISO reading to the question (W2-14); case a05. |
| Harness crash | 1 seen, 2 latent | Probe case e01 (as_of 2024-01-25) raises `KeyError: 'recent'` at agent/llm.py:529. A `None` forecast value would raise TypeError at agent/output.py:159. A gateway tool call without `id` or `name` would raise KeyError at agent/llm.py:307-308. | Missing defaults; `call_model` catches only `ModelError` (agent/core.py:193); `finalize` catches nothing around the guardrails (agent/core.py:274-280). | Clean stop on any failure in the model call or in finalize (W2-02); W2-22 later turns the gateway case into an error the model can fix. |
| Judgment, not harness | 2 | Golden case c03 (raw tmax 33.6, corrected 32.3, actual 33.9). Probe heat-wave case on 2024-05-28 (planned golden case c13, W2-03): tmax 41.0 corrected to 39.5, actual 41.2. | The correction weights over-correct days the raw forecast got right; c13's similar days are far away. | Week 3. c03 stays in the golden set and c13 joins it in W2-03, both failing and listed. |

The guardrails (agent/output.py) replace any raw value that differs from the tool's and log a
`guardrail` event. Only one of the 23 traces has such events: the weekend run
(runs/20261205-075710-838a88.jsonl), where two raw values and the date were swapped. That is the
mix-up fixed in 99a10a2 and 617cfc1, counted in the hallucinated row above.

## Refusals

The real model refused correctly in all four refusal cases. It refused the other-city (r01)
and nine-days-ahead (r02) questions with zero tool calls
(runs/20261204-120719-60bb3a.jsonl, runs/20261204-120728-1a27b9.jsonl), and the past-day (r03)
and before-data (r04) questions after one `get_forecast` call. Refusing without a call is the
right behaviour when the question alone rules the day out, so this is not a failure. Only the
README's wording is out of date (below).

## Open Week 1 items

| Item | Closed by |
|---|---|
| The weekend question has no golden case (README.md:85 says "none yet"). | Case a01-weekend (W2-15). |
| README row 4 says the agent "Refuses after one `get_forecast` call" (README.md:84). The real model refuses r01 and r02 with no call; only the scripted model always makes one. | README rewording (W2-19). |
| README line 3 still says Week 1. | W2-19. |
| README says "14 of 15" (lines 71 and 275); the count changes as the golden set grows. | W2-19, with the numbers from W2-18. |
| The README diagram still says "Claude SDK" (README.md:117), although that route was removed (DECISIONS.md, entry 15). | W2-19. |
| README says "46 tests" (README.md:216); `python -m pytest` runs 110 on this commit. | W2-19. |
| c03 still fails `not_worse`. | Week 3; it stays failing and listed. |

## Still to add

The three hand checks (a tool that dies, malformed data, an empty result) go in a section here
with the real-model pass (W2-18).
