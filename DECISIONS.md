# Decisions

Newest at the end. Each entry: what was decided, why, and what was measured.

## 1. Problem: correct a forecast, don't make one (4 Dec 2026)

Building a weather model is out of scope. Correcting an existing forecast with its own error
history is small, measurable, and needs judgement: which evidence to trust, and when not to
correct at all. Every answer can be scored later against what actually happened.

## 2. Data: Open-Meteo only for Week 1 (4 Dec 2026)

- **Actuals:** the Open-Meteo archive (ERA5 reanalysis blend), not station observations. It
  is complete, gridded, and the same grid cell as the forecast. It is not a thermometer
  reading at the airport, and its values can differ from the IMD station by a degree or more.
- **Past forecasts:** the Open-Meteo Previous Runs API (`<var>_previous_dayN`), folded from
  hourly to daily values. It has all five lead times from 24 Jan 2024.
- **IMD** station data is planned as a second "actual" in Week 2. It is not used yet.
- **Licence:** CC BY 4.0, credited in the README and `data/README.md`. The CSV (165 KB) is
  committed so the project runs offline.

## 3. Leakage guard: everything is read "as of" the asking day (4 Dec 2026)

Back-tests are only honest if the agent cannot see the future. The store takes `as_of` on every
read:

- A forecast for day D at lead L is visible only if D − L ≤ as_of.
- An actual for day D is visible only from D + 5 days. ERA5 arrives about 5 days late, so
  live use and back-tests see the same delay.
- `get_past_errors.track_record` and the scaling for similar-day search use only known days.

Tests check all three.

## 4. Similar days: standardised forecast features, Euclidean distance (4 Dec 2026)

- **Vector:** forecast tmax, tmin, log(1 + rain), max wind and mean humidity, plus the season
  as sin/cos of the day of year with 3× weight.
- **Scaling:** standardised with the mean and spread of the known history.
- **Store:** numpy over the CSV in the file store; a pgvector `VectorField(7)` with
  `L2Distance` in Postgres.
- **Known difference:** the database store standardises once at load time over all stored
  days, so the scale (never a neighbour's outcome) includes later days. The evals use the
  file store.
- **Why no text embedding model:** the features are numbers, so a language embedding of a
  weather report would add cost and noise without adding information.

## 5. The back-test changed the design (4 Dec 2026)

Before trusting any correction, `evals/backtest.py` compared simple no-model corrections with
the raw forecast. Setup: 181 asking days, Jun 2025 to Nov 2026, leads 1, 3 and 5.

| lead | method | tmax MAE | tmin MAE |
|---|---|---|---|
| 1 | raw | 0.80 | 0.87 |
| 1 | recent bias | 0.81 | 0.72 |
| 1 | similar days | 0.94 | 0.75 |
| 5 | raw | 1.30 | 1.24 |
| 5 | recent bias | 1.34 | 1.06 |
| 5 | similar days | 1.41 | 1.07 |

- **tmin:** the raw minimum runs too cool, and correcting it helps by about 15 to 20%.
- **tmax:** correcting the maximum makes it worse.
- **Same month in past years:** this bias was the worst signal (tmax MAE 1.16 at lead 1). The
  forecast's bias has drifted since 2024, so recent errors beat old ones.
- **Change made:** `get_past_errors` now returns a per-variable `track_record` (would
  correcting have helped on the last 60 known days?). The prompt tells the model to keep a
  variable at raw where it has not.

## 6. Framework: raw loop first, then LangGraph (4 Dec 2026)

Both engines run the same three steps from `agent/core.py`, so the comparison is only about
how the loop is expressed.

| | raw loop | LangGraph |
|---|---|---|
| Code for the loop | 36 lines | 42 lines |
| Loop overhead per run (25 runs, median, offline) | 0.3 ms | 4.3 ms |
| Control flow | visible `while` and `if` | named nodes and conditional edges; can be drawn |
| Next steps it makes easy | nothing extra | checkpointing, human-approval interrupts, streaming state, retries per node |

**Chosen: LangGraph** as the main engine. The raw loop stays as the reference and the test
oracle: both must give the same answer (`test_engines_agree`). LangGraph's overhead is a few
milliseconds against seconds per Claude call. Its graph maps directly to the Week 2 harness
work: an interrupt before a guardrail-changed answer, and checkpoints for the daily job.

The Claude call stays in our own adapter instead of `langchain-anthropic`. That keeps the
request explicit: effort, the refusal fallback, thinking blocks passed back unchanged, and
exact token counts in the trace.

Not chosen:

- CrewAI: built for several cooperating agents, and this is one agent with three tools.
- OpenAI Agents SDK and Google ADK: tied to their own providers; the model here is Claude.
- LlamaIndex: centred on document retrieval, and the data here is numeric.
- The Anthropic SDK's own tool runner: the shortest code, but it hides the steps the demo has
  to show.

## 7. Model: Claude Opus 5.5 with a scripted stand-in (4 Dec 2026)

- **Claude:** `claude-opus-5-5` at effort `medium`, with thinking on by default (no
  `thinking` parameter). Thinking blocks are passed back unchanged between turns.
- **Refusal fallback:** the server-side refusal fallback (`fallbacks="default"`, beta
  `server-side-fallback-2026-07-01`) is on by default, so a declined request is retried on the
  fallback model in the same call. The trace records `fallback_used` and the model that
  actually served each turn.
- **Tool choice:** no forced `tool_choice`. The tools are strict, and the prompt sets the order.
- **Why a stand-in:** the API key was requested on 3 Dec and had not arrived by 4 Dec. A
  deterministic stand-in with the same interface (`ScriptedModel`) lets the harness, tests and
  evals be built and run now, for free. It is labelled `scripted` everywhere and is never
  presented as a model.

## 8. Guardrails trust the tool, not the model (4 Dec 2026)

The final answer is parsed as JSON, and one repair turn is allowed. Then:

- the raw values are replaced with what `get_forecast` returned;
- temperature corrections are clamped to ±3 °C (the largest useful correction in the
  back-test was about 1.5 °C);
- rain is kept at 0 or more;
- an answer with no `get_forecast` result in the run is turned into a refusal.

Every change is written to the trace, and the eval fails a case whose answer needed one.

## 9. Evals: per-case checks plus an aggregate (4 Dec 2026)

- **Cases:** 15 cases, 11 back-tests across seasons and lead times, and 4 refusals (another
  city, 9 days ahead, a past day, before the data).
- **Per-case tolerance:** a corrected value may be at most 1.0 °C worse than raw on a single
  day, about one day's typical error. With 0.5 °C, three cases failed only because the raw
  forecast happened to be within 0.1 to 0.3 °C.
- **Aggregate check:** the agent's mean error for tmax and tmin must not exceed the raw
  forecast's. This is the check that matters.
- **Baselines:** raw, recent bias only and similar days only, printed next to the agent.
- **Result:** the one remaining failure (`c03`) is kept as an honest miss.

## 10. Django now, React later (4 Dec 2026)

Django holds the database models, the daily sync, the stored runs and a small JSON API that a
React page can call in a later week. The agent package does not need Django: it runs from the
CSV, which keeps the tests and evals free of any database. The API has no authentication yet
and is for local use only.

## 11. A second route to Claude: subAPI (4 Dec 2026)

The bootcamp lead suggested subAPI instead of an API key. It is a local gateway that speaks
the OpenAI Chat Completions format and runs the Claude Code CLI under the developer's own
login, so runs use the subscription allowance instead of a per-token bill.

- **Kept both routes.** `--model claude` (Anthropic SDK) stays the main path; `--model subapi`
  is added beside it. The loops do not change: `SubApiModel` translates the conversation to
  and from the Chat Completions format inside `respond()`, and is called with plain HTTP
  (`httpx`, already installed with `anthropic`), so no OpenAI package is added.
- **Tool calls are checked locally.** subAPI imitates tool calling through the prompt and
  rejects `strict: true`, so the schemas go without it. `run_tool` now checks every call
  against its schema (required keys, no extra keys, JSON types) for every model.
- **What the subAPI route loses:** thinking blocks, the refusal fallback and real token
  prices. Cost is recorded as $0.00 with `subscription: true` in the trace; the token counts
  are subAPI's own reported counts.
- **Platform:** subAPI is documented for macOS and Linux. Whether it runs on Windows is not
  checked yet; if it does not, the API key route is the fallback.

## 12. Ten years of history: later, with real past forecasts (4 Dec 2026)

The goal was 10 years of daily data. The data starts on 24 Jan 2024 (1,045 days) because that
is where the free archive of forecasts as they were issued 1 to 5 days ahead begins. An error
is forecast minus actual, so a day without a saved forecast gives the error checks and the
similar-day search nothing to use.

Options weighed:

- **Extend only the actuals to 2016** (ERA5 goes back that far): adds climate context for "the
  same month in past years", but the forecast columns stay empty, so the corrections do not
  improve. Not done before the Week 1 demo, to keep the tested data unchanged.
- **Open-Meteo Historical Forecast API** (from about 2021): rejected. It stitches the first
  hours of each model run together, so it is not a forecast made days ahead and would make
  errors look smaller than they are.
- **ECMWF TIGGE or reforecast archives:** real forecasts issued days ahead, 10 years and more.
  Chosen for later (Week 2 or 3). Needs an account, large GRIB downloads and a conversion step
  into the same daily table, then the evals and back-test re-run.
- **IMD:** no open archive of past forecasts.

Until then the README and the demo say plainly that the data covers 2024 onward.
