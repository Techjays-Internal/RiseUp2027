# Chennai forecast-correction agent

Rise Up 2027 bootcamp project (Engineering, Week 1: Frameworks).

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

Full output: `docs/demo-trace.txt`, `docs/demo-answer.json` and the JSONL trace
`docs/demo-trace.jsonl`. A refusal (Mumbai) is in `docs/demo-refusal-trace.txt`. The demo
run-sheet, with the commands in order and answers to likely questions, is `docs/DEMO.md`.

The same question with a real model (Claude Sonnet through subAPI, 4 Dec 2026) took the same
three tool steps and gave tmax 31.7 -> 31.6, tmin 22.0 -> 22.8, rain 0.0, confidence medium,
with no guardrail changes. It weighed the evidence itself: for tmax the recent errors and the
similar days disagreed, so it moved tmax by only 0.1 °C. 3 model calls, 22,171 tokens in, 1,818
out, 57 s. Answer and trace: `docs/demo-subapi-answer.json`, `docs/demo-subapi-trace.jsonl`.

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

## How it works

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
- **Two engines, one set of steps** (`agent/core.py`):
  - `agent/raw_loop.py`: a plain while loop.
  - `agent/graph.py`: a LangGraph `StateGraph` with `model`, `tools` and `finalize` nodes and
    conditional edges.

  Both reach a model only through `respond()` in `agent/llm.py`.
- **Model** (`agent/llm.py`):
  - `--model claude` uses `claude-opus-5-5` through the official `anthropic` SDK, with effort
    `medium` and the server-side refusal fallback, which is on by default
    (`AGENT_FALLBACKS=off` disables it). Billed per token.
  - `--model subapi` reaches Claude through subAPI, a local OpenAI-compatible gateway that runs
    the Claude Code CLI under your own login. It needs no key and uses the subscription
    allowance. Tool calls are imitated through the prompt, so `run_tool` checks every call's
    arguments against its schema. Thinking blocks and the refusal fallback are not available
    this way.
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
  - Commands `load_data`, `daily_sync`, `ask`, `run_evals` and `check_keys`.
  - A small JSON API for local use: `POST /api/ask` and `GET /api/runs/<id>`. It accepts only
    `application/json` and runs the billed Claude model only when `API_ALLOW_CLAUDE=true`.
  - React comes later.

## Run it

```powershell
python -m venv .venv; .\.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env

python -m agent.cli "Will it rain in Chennai tomorrow?"                    # live forecast, offline stand-in model
python -m agent.cli "Weather in Chennai on 2026-11-20?" --as-of 2026-11-18 --engine raw
pytest                                                                     # 36 tests, offline
python -m evals.run_evals                                                  # 15 cases, offline
python -m evals.backtest                                                   # no-model baselines over 18 months
```

With Claude (billed, about 3 model calls per question):

```powershell
ant auth login          # or put ANTHROPIC_API_KEY in .env
python manage.py check_keys
python -m agent.cli "Will it rain in Chennai tomorrow?" --model claude
python -m evals.run_evals --model claude
```

If Claude Code warns that its own `/login` is expiring, run `/login` there first.

With Claude through subAPI (no key; uses your Claude Code subscription allowance):

```powershell
# in the subAPI folder: claude auth login; copy .env.example .env; npm run doctor; npm start
python -m agent.cli "Will it rain in Chennai tomorrow?" --model subapi
python -m agent.cli "Will it rain in Chennai tomorrow?" --model subapi/claude-sonnet-5-5
python -m evals.run_evals --model subapi
```

Keep subAPI's `SUBAPI_ALLOW_EXTRA_USAGE=false` (its default), so a run stops at the plan limit
instead of moving on to paid extra usage.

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

Set `AGENT_STORE=db` to make `agent.cli` read from Postgres too.

## Results so far (offline, scripted stand-in)

`python -m evals.run_evals`: 14 of 15 cases pass, and the aggregate `beats_raw` check passes.
The miss (`c03`) is a hot May day where the raw forecast was already within 0.3 °C, so the
correction overshot.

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

The back-test over 18 months (`evals/backtest.py`) shows the real pattern: the raw minimum
temperature runs too cool and correcting it cuts its error by about 15 to 20%, while
correcting the maximum temperature makes it worse. That finding is why the agent checks
`track_record` per variable.

Design choices and the framework comparison are in [DECISIONS.md](DECISIONS.md).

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
```

### Branches

`main` holds what has been reviewed. `dev` is the integration branch. Each piece of work goes
on its own `feature/`, `fix/` or `chore/` branch cut from `dev`, then into `dev` by pull
request. `dev` moves to `main` by pull request.

## Credits

Weather data by [Open-Meteo.com](https://open-meteo.com/), CC BY 4.0. No client or company
data is used.
