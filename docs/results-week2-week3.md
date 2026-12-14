# Week 2 and Week 3 results

Cost, latency and pass rates of the golden set. Linked from the README's "Results so far".

## Week 2 cost and latency

`python -m evals.run_evals --engine raw` and `--engine graph`, 11 Dec 2026: scripted-model runs (no tokens,
no cost), because the subAPI gateway was not running. Real-model numbers are in the next section.

| Engine | Cases | Passed | Wall mean | median | p95 | Tokens in / out | Est. cost | ended_by |
|---|---|---|---|---|---|---|---|---|
| raw | 31 | 28 | 122 ms | 63 ms | 864 ms | 0 / 0 | n/a | answer 31 |
| graph | 31 | 28 | 144 ms | 77 ms | 1050 ms | 0 / 0 | n/a | answer 31 |

Both engines fail the same three cases on `not_worse`: `c03` as in Week 1, `c13` (a May 2024 heatwave)
and `a02-next-3-days`, whose second day's tmax is 2.7 °C off against the raw forecast's 1.3 °C. They
are judgement failures, kept in the set with the check unchanged. Aggregate `beats_raw` is FAIL: the
agent's tmax error is 1.16 °C against raw's 1.14 °C over the answered cases (tmin 0.91 against 1.08).

## Real-model cost and latency (Claude Opus 5.5 via subAPI)

`python -m evals.run_evals --model subapi`, graph engine, 12 Dec 2026, on dev `b2eab53`; full
summary in `docs/eval-subapi-opus-week3.md`. 28 of 31 cases pass (the same three `not_worse`
misses as above) and the aggregate `beats_raw` check passes: tmax error 1.11 °C against raw's
1.14 °C, tmin 0.90 against 1.08. Cost is list price × gateway tokens (decision 19): an estimate,
not a bill, since subAPI runs on the subscription.

| Group | Runs | Wall mean | median | p95 | Tokens in / out (mean) | Est. cost mean | total |
|---|---|---|---|---|---|---|---|
| all | 31 | 18.0 s | 17.3 s | 33.5 s | 12,842 / 1,303 | $0.077 | $2.40 |
| answered | 24 | 21.4 s | 18.8 s | 33.5 s | 15,256 / 1,590 | $0.093 | $2.23 |
| refused | 7 | 6.4 s | 6.1 s | 9.3 s | 4,563 / 319 | $0.025 | $0.17 |

Per step, from the run traces (`runs/*.jsonl`, `model_call` and `tool_call` events). The model is
98% of the wall time; the tools are 224 ms per run on average.

| Step | Calls | Mean time | Mean tokens in / out | Mean est. cost |
|---|---|---|---|---|
| Model call 1 (plan, first tools) | 31 | 4.4 s | 3,237 / 207 | $0.017 |
| Model call 2 (more tools, or a refusal) | 27 | 4.3 s | 3,569 / 184 | $0.018 |
| Model call 3 (the answer) | 24 | 11.7 s | 7,816 / 1,148 | $0.054 |
| Model call 4 (a repair or a last tool) | 2 | 8.0 s | 6,906 / 729 | $0.042 |
| `get_past_errors` | 31 | 213 ms | - | - |
| `find_similar_days` | 31 | 11 ms | - | - |
| `get_forecast` | 41 | under 1 ms | - | - |

The answer step costs the most: it reads every tool result and writes the JSON answer. Twice the
model returned JSON that did not parse; the repair turn (decision 8) fixed both.

The 18-month back-test (`evals/backtest.py`) shows the real pattern: the raw minimum runs too cool and
correcting it cuts its error by about 15 to 20%, while correcting the maximum makes it worse. That is
why the agent checks `track_record` per variable.

Design choices and the framework comparison are in [DECISIONS.md](DECISIONS.md).
