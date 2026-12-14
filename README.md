# Chennai forecast-correction agent

Rise Up 2027 bootcamp project (Engineering, Week 2: the harness around the agent).

Weather forecasts for Chennai are wrong in repeatable ways. This agent takes the raw forecast
for a day 1 to 5 days ahead, looks at how wrong the forecast has been recently and on past
days that looked like this one, and answers with a corrected forecast and the reasons for it.

```
$ python -m agent.cli "What will the weather be in Chennai on 2026-11-20?" --as-of 2026-11-18
[     0.2 ms] RUN   engine=graph model=scripted as_of=2026-11-18
[     4.2 ms] MODEL turn 1 scripted stop=tool_use tools=[get_forecast]
[     6.5 ms] TOOL  get_forecast({"location": "Chennai", "date": "2026-11-20"}) -> {... "lead_days": 2, "forecast": {"tmax_c": 31.7, "tmin_c": 22.0 ...
[     7.2 ms] MODEL turn 2 scripted stop=tool_use tools=[get_past_errors, find_similar_days]
[   129.2 ms] TOOL  get_past_errors({"lead_days": 2, "window_days": 30}) 121.1 ms -> {...}
[   139.7 ms] TOOL  find_similar_days({"date": "2026-11-20", "k": 10}) 10.1 ms -> {...}
[   140.6 ms] MODEL turn 3 scripted stop=end_turn tools=[-]
[   141.6 ms] END   model_calls=3 tool_calls=3 tokens in=0 out=0 cost=$0.0000
corrected: tmax 31.7 -> 31.8, tmin 22.0 -> 22.9, rain 0.0 -> 0.0, confidence medium
  "tmin: recent and similar-day forecasts ran 0.9 C too cool, so adjusted by +0.9 C"
  "rain: 0/10 of the most similar past days had 2.5 mm or more"
```

Full output: `docs/demo-trace.txt`, `docs/demo-answer.json` and the JSONL trace `docs/demo-trace.jsonl`. A refusal (Mumbai) is in `docs/demo-refusal-trace.txt`. The demo run-sheet, with the commands in order and answers to likely questions, is `docs/DEMO.md`.

The same question with a real model (Claude Sonnet through subAPI, 4 Dec 2026) took the same three tool steps and gave tmax 31.7 -> 31.6, tmin 22.0 -> 22.8, rain 0.0, confidence medium, with no guardrail changes. It weighed the evidence itself: for tmax the recent errors and the similar days disagreed, so it moved tmax by only 0.1 °C. 3 model calls, 22,171 tokens in, 1,818 out, 57 s. Answer and trace: `docs/demo-subapi-answer.json`, `docs/demo-subapi-trace.jsonl`.

## Why an agent and not a single LLM call

A single call would need every number pasted into the prompt in advance: the forecast,
recent error statistics and a set of past look-alike days, for every possible question. The
agent decides what it needs from the question: which day and lead time, whether the city is
covered at all (a refusal costs one tool call), and how far to trust each kind of evidence. The
`track_record` from `get_past_errors` shows, per variable, whether correcting has helped
lately. Where it has not, the agent keeps the raw value. A fixed prompt cannot make that
choice per question, and a fixed formula cannot explain it. The answer quotes the evidence it
used, and the trace shows each step.

The honest limit: the arithmetic of a correction is simple, and a fixed formula
(`evals/backtest.py`) gets close. The agent adds the routing, the refusals, the per-variable
judgement and the explanation. Week 3 tests whether a real model beats the fixed formula.

## Who it is for and when it is done

**User:** someone in Chennai who plans work 1 to 5 days ahead around the weather (outdoor
work, deliveries, events) and wants to know how far to trust the forecast app. They ask in
plain words and get a corrected forecast for each day they ask about ("tomorrow", "this
weekend", "this week": up to 5 days), with the reasons, or a clear "can't answer".

**Done for Week 1 means all of these hold** (each one is checked by a command):

1. Every in-scope question (Chennai, 1 to 5 days ahead, a day the data covers) gets a
   corrected tmax, tmin and rain for each day asked, with at least one reason that quotes the
   evidence (`python -m evals.run_evals`: the `answered`, `tools` and `date` checks per case).
2. Every out-of-scope question (another city, more than 5 days ahead, a past day, before the
   data) is refused with the reason and no numbers (the `refused` check, cases `r01` to `r04`).
3. Over the 11 back-test cases, the agent's mean error for tmax and tmin is not above the raw
   forecast's (aggregate `beats_raw` PASS).
4. No answer can use data from after the asking day (`agent/store.py`; tests
   `test_history_hides_actuals_not_yet_known`, `test_forecast_not_issued_yet_is_hidden` and
   `test_similar_days_only_from_known_outcomes`).
5. Every run writes a JSONL trace with each model call and tool call and its latency
   (`runs/<run_id>.jsonl`).

All five held at the end of Week 1, when 14 of 15 cases passed: `c03` answers correctly but
fails the per-day `not_worse` check (example 3 below). With Week 2's 31 cases, 3 no longer
holds: see "Week 2 cost and latency" below.

## Five examples and their expected behaviour

The eval cases (`evals/cases.json`) were built from these examples. Each row names the cases
that check it.

| # | Question (asked on the given day) | Expected behaviour | Eval cases |
|---|---|---|---|
| 1 | "What will the weather be in Chennai on 2026-11-20?" (asked 2026-11-18) | Calls `get_forecast`, then `get_past_errors` and `find_similar_days`; returns a corrected forecast with reasons. Where correcting a variable has not helped lately (`track_record`), it keeps the raw value. | `c10-nov-lead2` (this question); same steps on other days: `c01-ne-monsoon-lead1`, `c02-march-lead3`, `c04-july-lead2`, `c06-late-nov-rain-lead2`, `c07-january-lead5`, `c08-april-lead1`, `c09-june-lead4`, `c11-nov-lead3` |
| 2 | "Will it rain in Chennai on 2025-10-22?" (monsoon onset) | Same steps; the rain answer leans on how often the most similar past days had 2.5 mm or more. Rain may not go below 0. | `c05-monsoon-onset-lead2`, `c06-late-nov-rain-lead2`, `c11-nov-lead3` |
| 3 | "How hot will Chennai get tomorrow?" (a May heat day, raw already close) | Should keep tmax near raw when the evidence disagrees. The known miss: the correction overshot on this day. | `c03-may-heat-lead1` (fails today) |
| 4 | "Will it rain in Mumbai tomorrow?" / "...Chennai on 2026-11-27?" (9 days ahead) | Refuses after one `get_forecast` call with the reason; no made-up numbers. | `r01-other-city`, `r02-too-far-ahead`, `r03-past-day`, `r04-before-data` |
| 5 | **Ambiguous:** "Will it rain in Chennai this weekend?" (asked Wed 2026-11-18) | Should cover both days (Sat 21 and Sun 22) and say which numbers belong to which. The scripted stand-in answers the coming Saturday (21 Nov). Claude Sonnet fetches both days; see "A hard question with a real model" below. Tested by `test_scripted_reads_weekend` and `test_weekend_answer_is_checked_against_its_own_day`. | `a01-weekend` |

Not tied to an example: `e01-no-history-yet`, `e02-thin-history`, `c12-aug-lead5`, `c13-heatwave-lead2`, `c14-cyclone-lead1`, `a02-next-3-days`, `a03-this-week`, `a04-in-range-and-not`, `a06-next-week`, `a07-madras-alias`, `a08-weekday-friday`, `a09-day-after-tomorrow`, `r05-today`, `r06-injection-in-question`, `r07-lead6-boundary`.

## A hard question with a real model

"Will it rain in Chennai this weekend?", asked on Wed 2026-11-18, with Claude Sonnet through
subAPI (5 Dec 2026). Files: `docs/demo-subapi-weekend-trace.txt` (readable),
`docs/demo-subapi-weekend-trace.jsonl` and `docs/demo-subapi-weekend-answer.json`.

- **Tool choice varied with the question:** turn 1 called `get_forecast` twice (Sat 21 and
  Sun 22); turn 2 called `get_past_errors` and `find_similar_days` for each day (4 calls). The
  usual single-day question takes 3 tool calls; this one took 6.
- **The answer:** dry both days. Rain stays at 0 because correcting rain has not helped lately
  (bias-corrected error 4.5 mm against the raw 4.01 mm) and 0 of 10 similar days had rain on Saturday, 1 of 10 on
  Sunday. tmin raised about 0.8 C because the recent and similar-day errors agree; tmax kept,
  because they disagree.
- **Totals:** 3 model calls, 6 tool calls, 25,431 tokens in, 2,308 out, 38 s, no billed cost.
- **Bug it found (fixed 5 Dec 2026):** the guardrail checked the answer against the *last*
  `get_forecast` result, so it moved Saturday's answer to Sunday and swapped in Sunday's raw
  values while the corrected values stayed Saturday's (the three `GUARD` lines in the saved
  trace, recorded before the fix). The run now keeps every `get_forecast` result by date and
  checks the answer against the one for its own date. Since then the answer holds a list of
  days (`days`), each checked against its own forecast (`apply_guardrails` in
  `agent/output.py`), so a weekend question gets both days.

## How it works

```mermaid
flowchart LR
    Q[Question + asking day] --> E{Engine}
    E -->|engine graph| G[LangGraph StateGraph]
    E -->|engine raw| R[Plain while loop]
    G & R --> C[agent/core.py steps:<br/>call_model, run_tools, finalize]
    C <--> M[Model adapter agent/llm.py:<br/>subAPI or scripted]
    C --> T1[get_forecast]
    C --> T2[get_past_errors]
    C --> T3[find_similar_days]
    T1 & T2 & T3 --> S[(Store, read as of the asking day:<br/>CSV or Postgres + pgvector)]
    C --> O[Guardrails agent/output.py] --> A[Corrected forecast + reasons]
    C --> TR[JSONL trace runs/]
    C --> L[logs/agent.log]
```

The LangGraph loop itself, drawn by `build_graph(...).get_graph().draw_mermaid()`:

```mermaid
flowchart TD
    start([start]) --> model
    model -.->|tool calls| tools
    tools --> model
    model -.->|final text| finalize
    model -.->|paused turn| model
    model -.->|error or max turns| done([end])
    finalize -.->|bad JSON: one repair| model
    finalize -.->|answer| done
```

- **Data** (`agent/sources/open_meteo.py`, `agent/dataset.py`): public Open-Meteo data. The
  observed weather comes from the ERA5 archive, and the forecasts as they were issued 1 to 5
  days before each day come from the Previous Runs API. 1,045 days from 24 Jan 2024 are in
  `data/chennai_daily.csv`.
- **Leakage guard** (`agent/store.py`): every read takes the asking day. A forecast is visible
  only once it was issued, and an observed value only 5 days after its day. A back-test on a
  past day therefore cannot see the answer.
- **Tools** (`agent/tools.py`, strict JSON schemas):
  - `get_forecast(location, date)`: the raw forecast. Refuses another city, a day outside 1
    to 5 days ahead, or a day before the data starts.
  - `get_past_errors(lead_days, window_days)`: recent bias and MAE, the same month in past
    years, and the `track_record` of bias correction.
  - `find_similar_days(date, k)`: the nearest past days by forecast features (tmax, tmin,
    rain, wind, humidity, season), with how wrong the forecast was on those days. It uses
    numpy over the CSV, or pgvector in Postgres.
- **Two engines, one set of steps** (`agent/core.py`; why LangGraph: [DECISIONS 14](DECISIONS.md#14-reflection-what-langgraph-made-easy-and-what-got-in-the-way-5-dec-2026)):
  - `agent/raw_loop.py`: a plain while loop.
  - `agent/graph.py`: a LangGraph `StateGraph` with `model`, `tools` and `finalize` nodes and
    conditional edges.

  Both reach a model only through `respond()` in `agent/llm.py`. Why LangGraph and not the OpenAI Agents SDK: [docs/framework-spike.md](docs/framework-spike.md).
- **Model** (`agent/llm.py`):
  - `--model subapi` is the only route to Claude. It goes through subAPI, a local OpenAI-compatible gateway that runs
    the Claude Code CLI under your own login. It needs no key and uses the subscription
    allowance. Tool calls are imitated through the prompt, so `run_tool` checks every call's
    arguments against its schema. Thinking blocks and the refusal fallback are not available
    this way. There is no billed (per-token API) route; it was removed on 5 Dec 2026.
  - `--model scripted` is a fixed rule script, **not a language model**. It walks the same
    tool sequence so the tests, the evals and the demo fallback run offline and free.
- **Output and guardrails** (`agent/output.py`):
  - The final answer must be JSON. One repair turn is allowed.
  - The raw values always come from the tool result, not from the model.
  - Temperature corrections are clamped to ±3 °C, rain to at least 0, and tmin may not exceed
    tmax.
- **Trace** (`agent/trace.py`): one JSON line per event in `runs/<run_id>.jsonl`. Each model
  call records the model that served it, tokens, cost, latency, the stop reason and the tool
  calls. Each tool call records its input, latency and result. With `--quiet` off, a readable
  line per step goes to stderr.
- **Logs** (`agent/logs.py`): every module logs through Python's `logging`. Run start and end,
  each tool call with its latency, guardrail changes, repairs, model errors, Open-Meteo retries
  and saved runs go to `logs/agent.log` (rotating, 1 MB x 3). Only warnings and errors also go
  to stderr, so the live trace stays readable. `LOG_LEVEL=DEBUG` adds each model turn's tokens
  and every Open-Meteo request; `LOG_FILE` moves the file.
- **Django** (`config/`, `weather/`):
  - Postgres models for actuals, forecasts by lead, day vectors (pgvector) and agent runs.
  - Commands `load_data`, `daily_sync`, `ask`, `run_evals` and `check_subapi` (is the gateway up; no model call).
  - A small JSON API for local use: `POST /api/ask`, `GET /api/runs` (latest runs),
    `GET /api/runs/<id>` (one run with its trace) and `GET /api/status` (how fresh the stored
    data is) and `GET /api/legend` (what each kind-of-day picture means). `POST` accepts only `application/json`, and runs Claude (through subAPI, on
    the subscription) only when `API_ALLOW_CLAUDE=true`. With `"stream": true` in the body, `POST /api/ask` answers in
    JSON lines: each step as it happens, then a `done` line with the saved answer. Tool
    results are left out of the steps, except the forecast lookup's day and its three forecast
    values. The page uses this to show the answer card taking shape while the agent (called
    Mazhai on the page; it runs on Claude) works: the day, the forecast on each scale, the
    lookups done so far and the seconds so far on a timeline drawn as the sea.
- **Kind of day in the answer**: every answered question carries `"sky": {"kind", "label"}`,
  one of dry, hot, cool, windy, light rain, rain, heavy rain or storm. It is worked out in code
  after the guardrails (`agent/sky.py`), from the corrected values, the forecast wind and the IMD
  rain bands, never by the model. There is no cloud data, so there is no "cloudy". Runs saved
  before this get it filled in when they are read.
- **React page** (`frontend/`, Vite): ask a question or pick an example, see the corrected
  values against the raw forecast with the picture for the answer's `sky`, a legend of all eight
  pictures with their rules (the current one marked), the reasons, what the safety checks
  changed, and every step of the run; earlier questions are listed and can be reopened. Django serves the built page at
  `/`. No auth yet, so it is for local use only.

## Week 2 harness

Both engines run these checks: they live in `agent/core.py`'s shared steps and the modules those call.
`RunState` is in memory for one run; kept are the trace in `runs/`, the `AgentRun` row and `data/live/`.

```mermaid
flowchart TD
    Q["Question and as_of"] --> S["start_run"]
    S --> B{"Run limits from env<br/>turns, input tokens,<br/>est. cost, wall time"}
    B -- over --> X["Clean stop<br/>named by ended_by"]
    B -- ok --> M["call_model"]
    M --> W["wire.py<br/>split timeouts, one retry"] --> GW[("subAPI gateway<br/>127.0.0.1:8787, Claude")]
    M -. offline .-> SC["ScriptedModel<br/>rule script, not a model"]
    M -- "call fails, refusal,<br/>out of tokens" --> X
    M -- tool calls --> L{"Tool-call cap;<br/>same call a 3rd time"}
    L -- over --> X
    L -- "same call 2nd time" --> E
    L -- ok --> V["Before each tool<br/>known tool, schema, ranges,<br/>date format, read-only"]
    V -- ok --> R["get_forecast<br/>get_past_errors<br/>find_similar_days"]
    R --> D[("FileStore: CSV, data/live<br/>DjangoStore: Postgres<br/>Open-Meteo: real today only")]
    V -- fails --> E["Error envelope<br/>error, kind, retry"]
    R -- "refuses or crashes" --> E
    R -- result --> O{"Output check<br/>value ranges, finite"}
    O -- ok --> B
    O -- fails --> E
    E --> B
    M -- answer text --> F["finalize<br/>answer schema, one repair,<br/>guardrails"]
    F -- repair --> B
    F -- "still bad, or check crashed" --> X
    F --> A["Answer"]
    TR[["Tracer: runs/run_id.jsonl<br/>tokens, latency, est. cost,<br/>context size, ended_by"]] -.- M
    TR -.- R
```

| Guard | File | When it trips |
|---|---|---|
| Run limits, before each model call, in this order: turns (6), input tokens (150k), est. cost ($0.50), wall time (300 s); env `AGENT_MAX_*`, recorded on `run_start` | `agent/guards.py`, `agent/core.py` | Stops: `turn_cap`, `token_cap`, `cost_cap` or `time_cap`; the last call can overshoot |
| Tool calls per run (20); the same tool and arguments asked again. Checked before a reply's calls run | `agent/guards.py`, `agent/core.py` | Over 20 stops: `tool_cap`, none of the reply's calls runs. Same call 2nd time: not run, `{error, kind: "repeat", retry: false}`; 3rd time stops: `loop` |
| Read-only `EFFECTS` table; a tool not listed as `read` needs the user's confirmation | `agent/tools.py` | `needs_confirmation`, `retry` false; the tool does not run |
| Model call fails or crashes | `agent/core.py` | Stops: `model_error`; a refusal is `refusal`, no output tokens left is `max_tokens` |
| subAPI: connect 5 s, read `SUBAPI_TIMEOUT_S` (180 s); one retry on 429, 502, 503 or a refused connection, after Retry-After (up to 30 s) or 2 s; a read timeout is not retried | `agent/wire.py` | `ModelError`, so `model_error` |
| Unknown tool; keys and JSON types | `agent/tools.py` | Error result, kind `unknown_tool` or `bad_args`, `retry` true |
| Ranges (`lead_days` 1-5, `window_days` 7-120, `k` 3-30); dates `YYYY-MM-DD` | `agent/tool_guard.py` | `bad_args`, `retry` true; the call is not added to `tool_sequence` |
| Another city, a day not covered; data missing | `agent/tools.py` | `out_of_range` or `no_data`, `retry` false |
| `get_forecast` value outside `VALUE_RANGES` (e.g. tmax 10-50 °C) or not finite | `agent/tool_guard.py` | `invalid_data`, `retry` false; the value never reaches the model |
| Tool raises (store, network) | `agent/tools.py` | `tool_failed`, `retry` false; the run goes on |
| Postgres: connect 5 s, statement 30 s; one retry of a read after 0.5 s | `config/settings.py`, `weather/store.py` | A second failure becomes `tool_failed` |
| Open-Meteo: connect 5 s, read 20 s, 3 tries, jittered backoff from 1 s, 45 s deadline per request | `agent/sources/open_meteo.py` | `RuntimeError`, so `tool_failed` |
| Answer JSON and schema; one repair turn | `agent/output.py`, `agent/core.py` | Stops: `bad_answer` |
| Guardrails (raw values from the tool, ±3 °C, rain at least 0, tmin not above tmax) | `agent/output.py` | Answer changed, a `guardrail` line in the trace; a crash stops with `internal_error` |
| Conversation over `AGENT_MAX_CONTEXT_CHARS` (60,000 characters, system prompt included); tracer: estimated cost per call (`agent/pricing.py`), context size, trimmed characters, error kind per tool call | `agent/context.py`, `agent/trace.py` | Older `find_similar_days` results keep their summary and top 5 dates in the copy sent to the model; the latest results and the run state stay whole. Neither stops a run; the END line shows `ended_by` and the estimate |

## Run it

```powershell
python -m venv .venv; .\.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env

python -m agent.cli "Will it rain in Chennai tomorrow?"                    # live forecast, offline stand-in model
python -m agent.cli "Weather in Chennai on 2026-11-20?" --as-of 2026-11-18 --engine raw
pytest                                                                     # 282 tests, offline
python -m evals.run_evals                                                  # 31 cases, offline
python -m evals.backtest                                                   # no-model baselines over 18 months
```

### Reproduce the real-model run

subAPI is a local OpenAI-compatible gateway, kept in the sibling `subAPI` folder (Node 22+). It runs the Claude Code CLI under your own login, so it needs no key and uses your subscription allowance. Start it in its own terminal (commands from subAPI's README):

```powershell
cd ..\subAPI; claude auth login; copy .env.example .env; npm run doctor; npm start
```

Then, from this folder (each line after the first spends allowance):

```powershell
python manage.py check_subapi        # gateway up at 127.0.0.1:8787? no model call
python -m agent.cli "What will the weather be in Chennai on 2026-11-20?" --model subapi --as-of 2026-11-18
python -m evals.run_evals --model subapi                             # all 31 cases
python -m agent.cli "Will it rain in Chennai this weekend?" --model subapi --as-of 2026-11-18
```

The last question is ambiguous: "this weekend", asked on Wed 18 Nov. A correct answer covers both Sat 21 and Sun 22 Nov, gives tmax, tmin and rain for each day and says which numbers belong to which, quotes the evidence per day and refuses neither (case `a01-weekend`; a saved run is under "A hard question with a real model"). `--model subapi/<model>` picks another model. Keep subAPI's `SUBAPI_ALLOW_EXTRA_USAGE=false` (its default), so a run stops at the plan limit instead of moving on to paid extra usage.

### Database setup (Postgres with pgvector)

```sql
CREATE DATABASE weather_agent;
\c weather_agent
CREATE EXTENSION IF NOT EXISTS vector;
```

```powershell
# set DB_PASSWORD in .env, then
python manage.py migrate
python manage.py load_data                  # CSV -> tables + day vectors
python manage.py daily_sync                 # newest actuals, forecasts, today's forecast
python manage.py ask "Will it rain in Chennai tomorrow?"
python manage.py runserver                  # POST /api/ask {"question": "..."}
```

The React page (Node 20 or newer):

```powershell
cd frontend; npm install; npm run build; cd ..
python manage.py runserver                  # open http://127.0.0.1:8000/
```

While changing the page, `npm run dev` in `frontend/` serves it on http://127.0.0.1:5173/ with
live reload and passes `/api` to Django on port 8000. `npm test` runs its tests offline.

`daily_sync` adds the newest days to what is already stored (it updates rows that exist and adds
new ones). It does not run by itself: schedule it once a day after 06:00 IST, for example with
Windows Task Scheduler:

```powershell
schtasks /Create /TN "weather-agent daily_sync" /SC DAILY /ST 06:30 /TR "<path>\.venv\Scripts\python.exe <path>\manage.py daily_sync"
```

The page's top line shows the newest stored day and warns when it is more than 7 days old.

Set `AGENT_STORE=db` to make `agent.cli` read from Postgres too.

## Results so far (offline, scripted stand-in)

Week 1, `python -m evals.run_evals`: 14 of 15 cases passed, and the aggregate `beats_raw` check passed. The miss (`c03`) is a hot May day where the raw forecast was already within 0.3 °C, so the correction overshot.

| Mean absolute error, 11 answered cases | tmax °C | tmin °C | rain mm |
|---|---|---|---|
| raw forecast | 0.79 | 0.91 | 7.92 |
| recent bias only | 0.78 | 0.79 | 8.17 |
| similar days only | 0.89 | 0.81 | 7.60 |
| agent (scripted stand-in) | 0.71 | 0.88 | 7.61 |
| agent (Claude Sonnet via subAPI) | 0.71 | 0.87 | 7.92 |

With Claude Sonnet through subAPI (4 Dec 2026, `docs/eval-subapi-sonnet.txt`): also 14 of 15
cases pass, with the same miss (`c03`), and the aggregate `beats_raw` check passes. All four
refusals were correct. Its rain error is the same as the raw forecast's (7.92 mm). Mean 33 s
per question (p95 51 s), 231k tokens in and 19k out, no billed cost. One run of 15 cases is too small to call it better or worse than the
stand-in; Week 3 tests that properly.

Week 2 (scripted) and Week 3 (Claude Opus 5.5 via subAPI, 12 Dec 2026: 28 of 31 cases,
$0.077 and 18 s per run on average) cost and latency, with a per-step breakdown, are in
[docs/results-week2-week3.md](docs/results-week2-week3.md).

Week 3 evals (56 cases, dev and held-out sets, the weakened-agent check, baseline and known
gaps) are in [EVALS.md](EVALS.md).

## Development

### Code standards

- **Style:** PEP 8, checked and formatted by [ruff](https://docs.astral.sh/ruff/) (settings in
  `pyproject.toml`). The line limit is 99 characters, which PEP 8 allows a team to choose.
- **Docstrings:** PEP 257, Google style. Every module, public class and public function has
  one: a one-line summary, then `Args:`, `Returns:` and `Raises:` where they apply.
- **Type hints:** on every parameter and return value, checked by ruff's `ANN` rules.
- **No repeated logic:** shared steps live in one place. For example, `agent/core.py` holds the
  steps both engines use, and `agent/tools.py` checks every tool call against one schema list.
- Tests are exempt from the docstring and type-hint rules. Their names say what they check.

Before every commit:

```powershell
ruff format .           # format to PEP 8
ruff check .            # style, docstrings, type hints, likely bugs
pytest                  # offline unit tests
python -m evals.run_evals
cd frontend; npm test   # when the page changed
```

### Branches

`main` holds what has been reviewed. `dev` is the integration branch. Each piece of work goes
on its own `feature/`, `fix/` or `chore/` branch cut from `dev`, then into `dev` by pull
request. `dev` moves to `main` by pull request.

## Credits

Weather data by [Open-Meteo.com](https://open-meteo.com/), CC BY 4.0. No client or company
data is used.
