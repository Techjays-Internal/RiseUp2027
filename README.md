# On-call triage agent

An agent that takes a production alert, investigates logs, metrics, deploys and runbooks, and returns a triage report: the root cause, the evidence for it, and a suggested fix.

Rise Up 2027, Engineering track. Week 1: frameworks · Week 2: harness · Week 3: evals.

## The problem

**User:** the on-call engineer who just got paged, often at night and often for a service they don't know well.

**Task:** given one alert, work out what is actually broken and what to do about it. The hard part is that the alerted service is usually a victim (checkout-api errors because the database disk is full), and the logs are full of WARNs and ERRORs that were there before the incident started.

**Done looks like:** within a few minutes, a report that:
1. names the right root-cause category and the service where the cause actually is,
2. backs it with quotes that really appear in the logs, metrics or deploy history (no invented evidence),
3. suggests a fix a senior engineer would agree with,
4. uses a bounded number of steps and tokens.

**Why an agent and not one LLM call:** an hour of logs across nine components doesn't fit in a prompt, and most of it is noise. What to look at next depends on what the last query showed: a pool-exhaustion error leads to the pool metric, whose climb leads to the deploy list, which leads to a rollback. A single call has to guess which data to include before seeing any of it. The agent decides its own next query, and it can stop when it has enough.

### Example inputs and expected behaviour

| Alert | What the agent should do | Expected result |
|---|---|---|
| checkout-api 5xx rate 22% | See "db pool exhausted", check the pool metric (climbing since 09:30 with flat traffic), find the 09:30 deploy | `db_connection_leak` in checkout-api, roll back v2.14.0 |
| checkout-api 5xx rate 31% | Follow "No space left on device" to orders-db, see disk_pct at 100 and earlier WAL-archive failures | `disk_full` in orders-db, fix archiving and free space |
| checkout-api p95 latency 3.1s | Notice slow DB queries, but find the cache refusing connections and the cache pod evicted first | `cache_outage` in cache, not a DB problem |
| checkout-api 5xx rate 35% | See ENOTFOUND for one misspelt host starting exactly at a config change | `bad_config_deploy`, revert config-311 (not a DNS outage) |
| checkout-api non-2xx rate 9% | See only 4xx from one partner bot for three minutes, latency normal | `no_incident`: no action, tune the alert to exclude 4xx |

## How it works

```text
alert ──> agent loop ──────────────────────────────> triage report
            │  model call (via SubAPI)                 (submit_report tool:
            │    └─> tool calls                         category, service, summary,
            │          search_logs   get_metrics        evidence quotes, fix, confidence)
            │          list_deploys  read_runbook
            │    <── tool results (short text)
            │  repeat until submit_report or max steps
            └─> trace: every model call and tool call, with tokens and latency (runs/**.jsonl)
```

- **The world is synthetic and file-based.** `scenarios/generate.py` builds 13 one-hour incidents of the same small shop (checkout-api, inventory-svc, payments-gw, orders-db, cache, coredns on Kubernetes). Each scenario has one planted fault and the same background noise and red herrings. Every scenario folder has an `expected.json` with the right answer. No real customer data anywhere.
- **The tools** (`triage/world.py`) are plain read-only functions over those files. They return short text, because SubAPI resends the whole conversation on every step.
- **The agent comes in three versions** that share the same prompt, tools, report check (`check_report`) and trace events, so the same graders score all of them:

  | `--agent` | File | What owns the loop |
  |---|---|---|
  | `raw` (default) | `triage/agent_raw.py` | a hand-written loop, no framework |
  | `langgraph` | `triage/agent_langgraph.py` | a two-node LangGraph graph: model → tools → model … until `submit_report` is accepted or max steps |
  | `pydantic` | `triage/agent_pydantic.py` | a Pydantic AI agent; `submit_report` is a typed tool output, so the report is validated as a pydantic model before the run ends |

  The framework versions are imported only when selected, so `--agent raw` works even without them installed. How they were chosen (with Google ADK, which was tried and dropped) is in `DECISIONS.md` and the spike notes in `spikes/`.
- **Models** come from [SubAPI](https://github.com/arjun-techjays/subAPI), a local OpenAI-compatible gateway that runs requests through the Claude Code CLI subscription. The agent uses the standard `openai` SDK, so switching to a real API is a `.env` change.

## Setup

Needs Python 3.11+, Node 22+, and the Claude Code CLI signed in (`claude auth login`).

```sh
# 1. The model gateway (separate repo), in its own terminal
git clone https://github.com/arjun-techjays/subAPI subapi && cd subapi
cp .env.example .env            # set SUBAPI_DEFAULT_PROVIDER=claude
npm run doctor                  # checks the Claude CLI is installed and logged in
npm start                       # leave running: http://127.0.0.1:8787

# 2. This project, in a second terminal
cd oncall-triage
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
python -m pytest -q             # offline tests; no gateway or allowance needed
```

**SubAPI must be running** whenever you run the agent or the evals. The agent checks `/health` at startup and stops with a clear message if it isn't.

## Run the agent

```sh
python -m triage.run --list                              # scenario ids
python -m triage.run s07_bad_code_deploy                 # live trace, then the report
python -m triage.run s07_bad_code_deploy --model claude/haiku --max-steps 10
python -m triage.run s07_bad_code_deploy --agent langgraph   # or --agent pydantic
```

Each run writes its trace to `runs/single/<time>-<scenario>.jsonl`.

## Run the evals

```sh
python -m evals.run_evals                                # all 13 scenarios, default model
python -m evals.run_evals --model claude/haiku --name haiku-baseline
python -m evals.run_evals --scenarios s01_db_connection_leak,s06_disk_full
python -m evals.run_evals --agent pydantic --model claude/haiku --name week1-baseline-pydantic
```

Compare agents by running the same model with each `--agent` under its own `--name`.

**Week 1 baseline** (13 scenarios, one run each, `claude/haiku`, 2026-12-04). Full tables are in `runs/week1-baseline-{raw,langgraph,pydantic}/summary.md`.

| Agent | Pass | Avg steps | Avg tokens | Avg wall time |
|---|---|---|---|---|
| raw | 11/13 | 5.9 | 48,963 | 39.4 s |
| pydantic | 11/13 | 6.7 | 54,084 | 44.3 s |
| langgraph | 8/13 | 7.7 | 74,910 | 54.2 s |

All three miss s09 (answer `bad_config_deploy` instead of `downstream_rate_limit`) and s13 (answer `other` instead of `no_incident`). Two of LangGraph's misses (s04, s12) are gateway `502 invalid function-call response` errors that the raw agent's retry in `llm.chat()` absorbs. One run per case is a small sample. Run agents one after another rather than at once: SubAPI handles 2 requests at a time, and queued requests can hit the agent's 200 s timeout (`TRIAGE_TIMEOUT_S`).

Results go to `runs/<name>/`: `summary.md` (the table), `summary.json`, one result per case in `results/` and one trace per case in `traces/`. Re-running the same `--name` skips finished cases, so a run interrupted by a usage limit picks up where it stopped (`--fresh` starts over).

**What is checked (code only, no LLM judge yet).** A case passes when the agent:
- submitted a report,
- named the right root-cause category,
- named an acceptable affected service, and
- every evidence quote appears in what its tools actually returned (invented log lines fail).

Also reported, but not required to pass: whether it cited the key clue, whether the fix mentions the expected action, and whether it used the tools the case needs.

**Cost note.** A full run is 13 cases × about 5–10 model calls. Each call starts a CLI process, so expect several minutes per run, and it uses your Claude subscription allowance. Default model is `claude` (Sonnet, low effort).

## Project layout

```text
triage/
  agent_raw.py        the hand-written agent loop
  agent_langgraph.py  the same agent on LangGraph
  agent_pydantic.py   the same agent on Pydantic AI
  agent_adk.py        Google ADK spike, kept for reference; not registered, not in requirements.txt
  tools.py       tool schemas (OpenAI format), dispatch, report checks
  world.py       tool implementations over one scenario's files
  llm.py         SubAPI client, health check, minimal retry
  trace.py       JSONL trace with tokens and latency
  run.py         CLI for one scenario; AGENTS registry behind --agent
spikes/          notes from the framework spikes (LangGraph, Pydantic AI, Google ADK)
scenarios/
  generate.py    builds scenarios/data/ (deterministic; re-run after editing)
  data/<id>/     alert.json, logs.jsonl, metrics.json, deploys.json, expected.json
runbooks/        the runbooks the agent can read
evals/
  run_evals.py   runs the golden set, writes runs/<name>/summary.md
  graders.py     pass/fail checks
tests/           offline tests, including a scripted fake model
DECISIONS.md     dated decision log
```

## Known gaps (planned)

- **Framework agents (from the spikes):**
  - the LangGraph version calls the model through LangChain's client, so it skips the 429/502 retry in `llm.chat()`
  - the Pydantic AI version is async inside (`asyncio.run`), so `run()` can't be called from code that is already in an event loop
  - the offline tests cover the raw agent only
- **Week 2:**
  - full retry and backoff policy
  - schema validation of tool arguments
  - collapse repeated log lines
  - loop detection
  - cost estimate per run
  - write actions (rollback, restart) behind human approval
  - a prompt-injection test through a log line
- **Week 3:**
  - 50+ cases, split into a tuning set and a held-out set
  - an LLM judge for summary and fix quality, checked against hand labels
  - checks on the agent's sequence of steps, not just its answer
  - 3 runs per case to measure variance
  - a model-swap comparison
