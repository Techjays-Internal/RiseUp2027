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
| Wrong tool | 0 | Every tool call in the 23 real-model traces names one of the three tools (24 `get_forecast`, 19 `get_past_errors`, 19 `find_similar_days`). | - | An unknown tool name gets an error that lists the valid names (W2-05). Done: #47, #48. |
| Bad arguments | 0 seen, 2 latent | `fromisoformat` also accepts "20261120" and week dates such as "2026-W47-5" (agent/tools.py:78-81). A call is counted before its arguments are checked (agent/tools.py:297). | Lenient date parsing; counting order. | Date pattern and range table checked before the tool runs; count after the check (W2-05). Done: #47, #48. |
| Gave up early | 2 runs | runs/20261205-074927-6ec794.jsonl and runs/20261205-075020-8e1c37.jsonl end with "subAPI error 502 provider_error: claude CLI failed. Run npm run doctor; check model access and CLI compatibility." after zero model calls. They came 53 s apart (07:49:27 and 07:50:20); the next real-model run that worked started at 07:57:10. | One request with no retry (agent/llm.py:217-280). The gateway's CLI failed twice within a minute, so one retry may not have recovered these runs. | One retry on 429, 502 and 503, honouring Retry-After up to 30 s (W2-04); if the retry fails too, the run still stops cleanly with the reason. Done: #45. |
| Looped | 0 seen, latent | No repeated identical call in the 23 traces. Audit probe: a fake model repeating one call made 300 identical calls inside 6 turns. Only `MAX_TURNS = 6` limits a run (agent/core.py:27, 188). | No tool-call cap and no repeat check. | Tool-call cap of 20, an error on a repeated call, a loop stop (W2-12). Done: #61, #62. |
| Hallucinated (wrong day) | 1 in probe, 1 fixed earlier | Probe case t01 (planned golden case a05, W2-14): "20/11/2026" asked on 2026-11-18 was answered for 2026-11-19, because the scripted date reader falls back to tomorrow (agent/llm.py:459). The weekend mix-up (docs/demo-subapi-weekend-trace.txt) was fixed in 99a10a2 and 617cfc1 (5 Dec). | DD/MM/YYYY dates are not read. | agent/dates.py adds the ISO reading to the question (W2-14); case a05. Still open (PR-12, DD/MM dates). |
| Harness crash | 1 seen, 2 latent | Probe case e01 (as_of 2024-01-25) raises `KeyError: 'recent'` at agent/llm.py:529. A `None` forecast value would raise TypeError at agent/output.py:159. A gateway tool call without `id` or `name` would raise KeyError at agent/llm.py:307-308. | Missing defaults; `call_model` catches only `ModelError` (agent/core.py:193); `finalize` catches nothing around the guardrails (agent/core.py:274-280). | Clean stop on any failure in the model call or in finalize (W2-02); W2-22 later turns the gateway case into an error the model can fix. W2-02 done: #44. Tool output checks (W2-06) done: #53, #54, #55. Still open: W2-22, and the Open-Meteo payload checks (PR-06b). |
| Judgment, not harness | 3 | Golden case c03 (raw tmax 33.6, corrected 32.3, actual 33.9). Probe heat-wave case on 2024-05-28 (planned golden case c13, W2-03): tmax 41.0 corrected to 39.5, actual 41.2. Golden case a02-next-3-days (added in Week 2): the second day's tmax is 2.7 °C off against the raw forecast's 1.3 °C (scripted golden-set run, 11 Dec 2026). It fails `not_worse` on both scripted engines and with the real model. | The correction weights over-correct days the raw forecast got right; c13's similar days are far away; in a02 the tmax correction moves day 2 away from a raw value that was already close. | Week 3. c03 stays in the golden set and c13 joins it in W2-03, both failing and listed. c13 added in #44 (W2-03). a02 is kept with its check unchanged, failing and listed. |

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
| The weekend question has no golden case (README.md:85 says "none yet"). | Case a01-weekend (W2-15). Done: #56, #57, #58. |
| README row 4 says the agent "Refuses after one `get_forecast` call" (README.md:84). The real model refuses r01 and r02 with no call; only the scripted model always makes one. | README rewording (W2-19). Done: #63. |
| README line 3 still says Week 1. | W2-19. Done: #63. |
| README says "14 of 15" (lines 71 and 275); the count changes as the golden set grows. | W2-19, with the numbers from W2-18. |
| The README diagram still says "Claude SDK" (README.md:117), although that route was removed (DECISIONS.md, entry 15). | W2-19. Done: #63. |
| README says "46 tests" (README.md:216); `python -m pytest` runs 110 on this commit. | W2-19. |
| c03 still fails `not_worse`. | Week 3; it stays failing and listed. |

## Before and after

Measured Sat 12 Dec 2026 with the scripted model and a fake model only. "Before" is a
temporary detached worktree at `3df3ae7` (dev before Week 2); "after" is `dev` at `b2eab53`.
The probe script lived outside the repo; it calls `raw_loop.run` and `graph.run` with
`runs_dir=None` and prints the answer status, `totals["model_calls"]`, the length of
`tool_sequence` and `error`. Both engines printed the same lines, so one is shown.

```
git worktree add --detach ../tmp-w3-05-before 3df3ae7
python probe.py ../tmp-w3-05-before    # before
git worktree remove ../tmp-w3-05-before
python probe.py .                      # after
```

**e01, harness crash.** "What will the weather be in Chennai tomorrow?" asked on 2024-01-25,
`ScriptedModel()`.

```
before: CRASH KeyError: 'recent'
after:  status=ok model_calls=3 tool_calls=3 error=None
```

**Loop probe.** A fake model that asks for the same `get_forecast` call
(`{"location": "Chennai", "date": "2026-11-20"}`) on every turn, asked on 2026-11-18.

```
50 per turn, before: status=error model_calls=6 tool_calls=300
                     error=stopped after 6 model turns without an answer
50 per turn, after:  status=error model_calls=1 tool_calls=0
                     error=stopped before running 50 more tool calls: 0 already made, limit 20
1 per turn, before:  status=error model_calls=6 tool_calls=6
                     error=stopped after 6 model turns without an answer
1 per turn, after:   status=error model_calls=3 tool_calls=1
                     error=stopped: get_forecast was asked for 3 times with the same arguments
```

Before, only `MAX_TURNS` ended the loop, after 300 tool calls. After, the cap (W2-12) stops
the run before any of the 50 calls runs, and a single repeated call runs once and stops on
the third ask.

The "before" lines were checked a second time from a `git archive 3df3ae7` copy (no
worktree) and matched. `tests/test_failure_analysis_probes.py` reruns the three probes on
both engines and checks each "after" line above word for word; on the `3df3ae7` code all
six of its cases fail with the "before" results.

**Real model.** On 12 Dec 2026 the 31-case golden set ran once with Claude Opus 5.5 through
subAPI on `dev` at `b2eab53`. Its cost and latency write-up is a separate ticket (W3-06);
this note stands without it. 28 of 31 passed; the
misses are c03, c13 and a02 on `not_worse`, as with the scripted model. Twice the answer was
not valid JSON, and the one repair turn (agent/core.py) fixed both. No run hit the tool-call
cap or the repeat stop: all 31 ended with an answer.

## Still to add

The three hand checks (a tool that dies, malformed data, an empty result) go in a section here
with the real-model pass (W2-18).
