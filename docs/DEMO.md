# Demo run-sheet

Commands for the 2-minute recording and the 10-minute Show & Tell. Every command runs offline
with the scripted stand-in model, so the demo does not depend on the network or a login.

## Before you start

```powershell
cd weather-agent
.\.venv\Scripts\activate
python -m pytest -q          # 46 passed: everything is in order
```

Use a large terminal font. Keep `docs/demo-subapi-trace.jsonl` open in an editor tab, ready to
show what a real Claude run looks like.

## 2-minute recording

| Time | Show | Say |
|---|---|---|
| 0:00 | README, top | "Chennai forecasts are wrong in repeatable ways. The agent takes the raw forecast for 1 to 5 days ahead, checks how wrong it has been, and returns a corrected forecast with reasons." |
| 0:20 | Command 1 (below) | "Three tools: the forecast, the recent errors, and the most similar past days. The trace shows every model turn and tool call with its timing." |
| 0:55 | Command 3 | "A city it doesn't cover is refused after one tool call. No made-up answer." |
| 1:10 | Command 6 | "15 eval cases: 14 pass, and it beats the raw forecast on average. The one miss is a day where the raw forecast was already right." |
| 1:40 | `docs/demo-subapi-trace.jsonl` | "With real Claude Sonnet it takes the same three steps and gives nearly the same answer. Built with LangGraph, with a plain loop as the reference." |

## 10-minute Show & Tell

1. **The problem (1 min).** README, first paragraph. The agent corrects an existing forecast
   rather than making a new one, so every answer can be scored against what happened.
2. **One question, live trace (2 min).**

   ```powershell
   python -m agent.cli "What will the weather be in Chennai on 2026-11-20?" --as-of 2026-11-18
   ```

   Walk the trace: turn 1 calls `get_forecast`; turn 2 calls `get_past_errors` and
   `find_similar_days` together; turn 3 answers. Point at the latency on each tool line and at
   the `END` totals. Open the JSONL path it prints: one line per event.
3. **The same question on the plain loop (30 s).**

   ```powershell
   python -m agent.cli "What will the weather be in Chennai on 2026-11-20?" --as-of 2026-11-18 --engine raw --quiet
   ```

   Same answer. Both engines run the same steps from `agent/core.py`; the test
   `test_engines_agree` holds them to it.
4. **Refusals (1 min).**

   ```powershell
   python -m agent.cli "Will it rain in Mumbai tomorrow?" --as-of 2026-11-18
   python -m agent.cli "Will it rain in Chennai on 2026-11-28?" --as-of 2026-11-18
   ```

   Another city, and a day 10 days ahead. Each stops after one tool call with the reason.
5. **Guardrails (1 min).** `agent/output.py`. The raw values always come from the tool, never
   from the model. Corrections are clamped to ±3 °C, rain can't go below 0, and tmin can't
   exceed tmax. One repair turn for a bad JSON answer. With subAPI, every tool call's
   arguments are checked against its schema.
6. **Evals (1.5 min).**

   ```powershell
   python -m evals.run_evals
   ```

   14 of 15 pass, aggregate `beats_raw` PASS. Explain the miss (`c03`).
7. **What the data showed (1.5 min).**

   ```powershell
   python -m evals.backtest
   ```

   Correcting the minimum temperature cuts its error about 15 to 20%; correcting the maximum
   makes it worse. That is why `get_past_errors` returns a `track_record` per variable and the
   agent can keep the raw value.
8. **Real model (1 min).** `docs/demo-subapi-trace.jsonl`: Claude Sonnet through subAPI,
   3 model calls, 22,171 tokens in, 57 s. On the 15 eval cases also 14/15
   (`docs/eval-subapi-sonnet.txt`), mean 33 s per question. Then the hard one,
   `docs/demo-subapi-weekend-trace.txt`: "this weekend" made it fetch both days (6 tool calls),
   and the `GUARD` lines show the bug it found: the guardrail checked Saturday's answer against
   Sunday's forecast. Fixed the same day (`forecast_for` in `agent/core.py`).
9. **Next (30 s).** Week 2: IMD station data as a second source of the actual weather, and a
   LangGraph interrupt before an answer the guardrails changed.

## Likely questions

- **Why LangGraph, and why also a plain loop?** LangGraph is the main engine: named nodes and
  conditional edges, and next week's interrupts and checkpoints come built in. The plain loop
  is the reference; both must give the same answer. LangGraph adds a few milliseconds a run
  against seconds per Claude call. Details: `DECISIONS.md` section 6.
- **Is the scripted model an LLM?** No. It is a fixed rule script that walks the same tool
  calls, so the tests, evals and this demo run offline and free. The real model runs through
  `--model subapi` (Claude on the subscription, no API key).
- **How do you stop it from seeing the future?** Every read takes the asking day. A forecast is
  visible only once it was issued, and an observed value only 5 days after its day
  (`agent/store.py`). A back-test on a past day cannot see the answer.
- **What stops a made-up number?** The raw values are copied from the tool result, not the
  model's text, and the correction is clamped.
- **Latency and cost?** Offline: under 150 ms a question. Claude Sonnet via subAPI: mean 33 s,
  p95 51 s, about 15k tokens in per question, no billed cost (subscription).
- **Why only data from 2024, not 10 years?** Free archives of forecasts as they were issued
  start in 2024, so every day since then is used rather than made-up older forecasts. The next
  step is the ECMWF TIGGE archive for 10 years of real past forecasts (`DECISIONS.md` section
  12).
- **What doesn't work yet?** It overcorrects when the raw forecast was already right (`c03`),
  rain is hard to improve, and the answer format holds one day, so a weekend question puts the
  second day in the reasons (README, example 5). The Postgres store was run end to end on 4 Dec 2026: the evals, back-test and
  demo answer are identical from the CSV and from Postgres.
- **Who is it for, and when is it done?** README, "Who it is for and when it is done": five
  checks, each run by a command.

## If something breaks

The saved outputs are in `docs/`: `demo-trace.txt` and `demo-answer.json` (step 2),
`demo-refusal-trace.txt` (step 4), `demo-subapi-trace.jsonl` and `eval-subapi-sonnet.txt`
(step 8).
