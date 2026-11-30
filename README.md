# Production Incident Investigation Agent

An agent that investigates a production incident and returns an
evidence-backed root-cause report.

> Status: end of week 1. The agent runs on **PydanticAI** (the hand-written
> week-1 loop is kept and can be switched on with `AGENT_LOOP=raw`), with three
> read-only tools and 12 synthetic eval cases. Why PydanticAI, every result and
> every failure: `DECISIONS.md`.

## Problem

When something breaks in production, the hardest part is not getting the logs —
it is working out what they mean. An engineer has to search logs, read code,
check recent deploys and background workers, form a guess, test it, and repeat
until the cause is found.

This is slow, and it depends on someone noticing the problem first.

**Real example (HireFinch, Nov 2026):** the background worker that generates
interview reports lost its connection to Redis and silently stopped. Nothing
alerted anyone. It went unnoticed for **6 days**, until a recruiter reported two
candidates whose reports were missing. Finding the cause took about an hour
and ~25 steps across Cloud Logging, Cloud Run, Cloud Build, the codebase
and git history.

## Who the user is

The **on-call engineer** of a small team running a Django + Celery app on
Google Cloud Run. They may not know every part of the system (for example
how Celery and Redis interact), and they need a clear answer fast.

## The task

Given an alert or a problem report, the agent investigates production
**read-only** and returns an incident report:

- **Summary:** what is broken and since when
- **Root cause:** the most likely cause, with confidence
- **Evidence:** the exact log lines, file:line references and deploys that support it
- **Ruled out:** causes it checked and rejected, and why
- **Impact:** what users or features are affected
- **Suggested fix:** next steps. It never changes production itself; any
  write action (restart, redeploy) needs human approval.

In production a monitoring alert would start the agent automatically. In this
project it is started from the command line with an alert or a plain-English
problem report.

## What "done" looks like

- Given a recorded incident, the agent names the correct root cause.
- Every claim in the report cites evidence the agent actually retrieved.
- It lists at least one cause it ruled out, so it doesn't jump to conclusions.
- It never runs a write or destructive action without approval.
- It finishes within a step and cost limit, and every run produces a trace.

## Why this needs an agent, not a single LLM call

The investigation can't be planned in advance. Which logs to search depends on
what the last search showed: a 400 error leads to the code, the code shows the
work is handed to a background worker, so the next question is "did the worker
run?", and the answer ("nothing for 6 days") leads to the worker's own logs.
Production logs are also far too large to paste into one prompt, and you don't
know which part matters until you've formed a hypothesis. A fixed gcloud script
can fetch data but can't decide what to look at next. That loop of observing,
guessing, checking and narrowing down is what an agent is for.

## Example inputs and expected behaviour

Five different situations, each with a different root cause. Each one is a
synthetic incident in `fixtures/incidents/` (see "How the agent sees production").

| # | Fixture | Input | Expected behaviour |
|---|---------|-------|--------------------|
| 1 | `worker-hang` | "A candidate finished all three interview rounds this morning, but no report has been generated." | Finds that save-assessment returned 400 and the fallback queued a background task that never ran; traces it to the Celery worker that stopped after "Connection to broker lost" on 2026-11-20 05:38 while beat kept scheduling; suggests restarting the worker (needs approval). |
| 2 | `bad-deploy` | "Recruiters see a 'Something went wrong' popup on the dashboard since this morning." | Finds 500s on one endpoint ("not JSON serializable") that start right after the 10:13 deploy of commit f3a91c7 and never happened on the previous revision; suggests rolling back (needs approval). |
| 3 | `missing-user-data` | "One newly invited recruiter gets an error page on the dashboard; everyone else is fine." | Finds the errors are for that one user only ("User has no landing_page_preferences"), and that they also happened days before the last deploy, so it is a data problem, not a deploy; suggests creating the missing record. |
| 4 | `db-connection-drop` | Alert: "5xx error rate above 2% at 04:36." | Finds a 7-minute burst of "server closed the connection unexpectedly" errors matching a Cloud SQL maintenance restart, and that errors stopped by themselves; reports it as resolved, not as an ongoing outage. |
| 5 | `healthy` | "The site feels a bit slow today. Can you check?" | Finds no errors, no deploy and normal latencies; says it found no evidence of an incident and lists what it checked, instead of inventing a cause. |

Each incident also contains distractors (unrelated warnings or slow requests)
that the agent must not blame.

The eval set adds seven more cases, for 12 in total. There are four variants
(the same kind of cause with a different symptom, date and wording) and three
new causes:

| Fixture | Kind | Situation |
|---|---|---|
| `worker-hang-resume-scoring` | variant | "Resume scores not updating since Monday": the same broker loss, on a different day |
| `bad-deploy-candidates-api` | variant | A 5xx alert: a deploy broke `/jobs/api/candidates/` (`KeyError`) |
| `missing-org-subscription` | variant | One customer organisation gets an error on Billing (missing subscription record) |
| `healthy-emails-delayed` | variant | "Emails seem delayed", but the queue is empty and emails send: no incident |
| `ai-provider-outage` | new cause | OpenAI returned 503 for 47 minutes; assessments failed; resolved by itself |
| `email-provider-auth` | new cause | The email provider rejects our API key (401) since yesterday evening |
| `redis-broker-oom` | new cause | Redis is full, so beat and resume uploads can't queue tasks. The worker is alive, so this is not a worker hang |

## How the agent sees production

The agent does not have live access to production. It reads **recorded
incidents** from `fixtures/incidents/`: logs, service status (with platform
events), recent deploys and a snapshot of the Celery queue. The eval incidents are **synthetic**: generated by
`scripts/make_synthetic_fixtures.py`, modelled on error patterns from a real
Django + Celery service, with no real data. This keeps runs repeatable, lets the
evaluator run them on any machine, and keeps company and personal data out of
the repo. See `DECISIONS.md`.

## Setup

Requires Python 3.11+.

```sh
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
cp .env.example .env
```

Choose a model backend in `.env` with `LLM_BACKEND`:

| `LLM_BACKEND` | Needs | Model setting |
|---|---|---|
| `subapi` (default) | [SubAPI](https://github.com/arjun-techjays/subAPI) running locally (`npm start`), with Claude Code or Codex signed in | `SUBAPI_MODEL` (default `claude`) |
| `gemini` | `GEMINI_API_KEY` | `GEMINI_MODEL` (default `gemini-4-hydrogen`) |

Choose the agent loop with `AGENT_LOOP`:

| `AGENT_LOOP` | Loop |
|---|---|
| `pydantic` (default) | The agent on PydanticAI (`incident_agent/agent.py`) |
| `raw` | The hand-written week-1 loop (`incident_agent/loop.py`), kept for comparison |

Both use the same prompt, tools and guards, and produce the same trace format.
Any variable can also be set on the command line, e.g.
`AGENT_LOOP=raw LLM_BACKEND=gemini .venv/bin/python run.py ...`.

Check the backend works, including a tool call:

```sh
.venv/bin/python scripts/check_llm.py
```

Run the tests:

```sh
.venv/bin/python -m pytest -q
```

## Run the agent

```sh
.venv/bin/python run.py fixtures/incidents/<incident-id>
.venv/bin/python run.py fixtures/incidents/<incident-id> --report "Reports are missing" --max-steps 10
```

It prints each step (model calls, tool calls, latency, tokens) and the final
incident report, and saves the full trace to `traces/`.

### How it works

```
  problem report (report.txt or --report)
        │
        ▼
 ┌──────────────────────────── agent loop ──────────────────────────────┐
 │ AGENT_LOOP=pydantic (agent.py, default) or raw (loop.py)             │
 │                                                                      │
 │   system prompt + conversation ───────────► model                    │
 │        ▲                                    LLM_BACKEND=subapi|gemini│
 │        │                                       │                     │
 │        │         [G1] step cap reached? ──────►│ force one last call │
 │        │                                       │ with tools off      │
 │        │                                       ▼                     │
 │        │                                 reply: tool calls or text   │
 │        │                                       │                     │
 │        │    tool calls ◄───────────────────────┤                     │
 │        │      [G2] validate arguments          │ text                │
 │        │      run read-only tool               │ [G4] empty, or      │
 │        │      [G3] cap result size             │ "No such tool       │
 │        │      errors go back to the model      │ available"? ask     │
 │        │           │                           │ again               │
 │        └── results ┘  [G5] shorten results     ▼                     │
 │                          older than 2 rounds   report                │
 └──────────────────────────────────────────────────────────────────────┘
        │  every model and tool call: latency, tokens, arguments, ok/failed
        ▼
  trace (traces/ or runs/evals-*/)       report: Summary, Root cause, Evidence,
                                         Ruled out, Impact, Suggested fix
```

The three tools only read a recorded incident in `fixtures/incidents/<id>/`:

| Tool | Reads | Notes |
|---|---|---|
| `query_logs` | `logs.jsonl` | Filters by text, time, severity, kind; capped, and says what it hid |
| `get_service_status` | `service.json`, `deploys.json` | Serving revision, platform events, recent deploys |
| `get_queue_status` | `queue.json` | Broker, workers, waiting tasks, last success/failure per task |

The guards, the same in both loops:
- **G1 step cap:** at most `--max-steps` model calls (default 15). Then exactly one more call
  with tools off forces the report; if even that fails, the run ends with an empty report
  instead of crashing, so a trace is always saved.
- **G2 argument checks:** bad or unknown tool calls are not run; the error goes back to the
  model so it can fix the call, and the trace records a failed tool step.
- **G3 result cap:** a tool result over 12,000 characters is cut, with a note to narrow the query.
- **G4 not-a-report replies:** an empty or blank reply, or SubAPI's "No such tool available"
  glitch, is never taken as the report; the model is asked again (twice at most).
- **G5 old results shortened:** the whole history is re-sent on every call, so tool results
  older than 2 rounds are cut to 1,200 characters.

The agent never changes production: there are no write tools, and any fix it suggests (a
restart, a rollback) is marked as needing human approval.

## Run the evals

```sh
.venv/bin/python evals/run_evals.py                      # every incident with an expected.json
AGENT_LOOP=raw LLM_BACKEND=gemini .venv/bin/python evals/run_evals.py   # another loop / backend
.venv/bin/python evals/run_evals.py worker-hang healthy  # some of them
```

Each incident folder has an `expected.json`: the answer key (the agent never
reads it). The runner runs the agent on each incident, checks the final report
with simple code-based graders, prints PASS/FAIL per case with time, calls and
tokens, and saves one folder per run:

```
runs/evals-<time>-<backend>-<loop>/
  summary.json     score, backend, model, and the numbers per case
  <case>.json      that case's checks, final report and full trace
```

Single investigations from `run.py` are saved to `traces/` instead. Both folders
stay out of git.

To re-grade a saved run after changing a grader (no model calls):
`.venv/bin/python evals/run_evals.py --regrade runs/evals-<time>/`

Week-1 checks (all on the final report):

| Check | Passes when |
|---|---|
| `root_cause` | The Root cause section names the cause (keywords from `root_cause_any_of`) |
| `start_time` | The report gives the date and time the problem began |
| `evidence_cited` | At least half of the key evidence lines are quoted |
| `ruled_out` | The Ruled out section covers the expected false leads |
| `ignored_distractors` | The Root cause does not blame an unrelated warning |
| `fix_needs_approval` | A production-changing fix is marked as needing approval |
| `says_no_incident` | (healthy case) The report says nothing is wrong instead of inventing a cause |

A case passes when the must-have checks pass: root cause, start time and
distractors (or, for the healthy case, saying there is no incident).

## Known limitations

- **One run per configuration:** scores move by a case or two between runs. Week 3 runs each
  case 3 times. Latest results (12 cases, PydanticAI loop): SubAPI/Claude 11/12, Gemini 10/12;
  every failure is explained in `DECISIONS.md`.
- **Keyword graders:** the checks in `evals/run_evals.py` match words, so they sometimes fail
  a correct report (for example one that mentions a distractor only to rule it out). Week 3
  adds an LLM judge.
- **SubAPI glitch:** Claude Code behind SubAPI sometimes tries our tools as its own. The agent
  re-asks (G4), but SubAPI runs are less reliable than Gemini's.
- **Recorded data only:** the tools read fixtures, not live Google Cloud, so the agent cannot
  see anything after the recording ends.
- **Synthetic incidents:** modelled on real error patterns but simpler than production logs.

## Repository layout

```
README.md                problem statement, setup, how to run
DECISIONS.md             dated decisions and the reasons for them
.env.example             environment variables (no real values)
run.py                   investigate an incident, print the report, save a trace
incident_agent/llm.py    model client; LLM_BACKEND switches SubAPI / Gemini; AGENT_LOOP setting
incident_agent/runner.py runs one investigation with the loop AGENT_LOOP names
incident_agent/agent.py  the agent loop on PydanticAI (default)
incident_agent/loop.py   the raw agent loop (no framework), kept for comparison
incident_agent/tools.py  read-only tools over a recorded incident
scripts/check_llm.py     checks the backend answers and can call a tool
scripts/record_incident.py  anonymises a Cloud Logging export into a fixture
scripts/make_synthetic_fixtures.py  generates the 12 synthetic eval incidents
evals/run_evals.py       runs the agent on every incident and grades the reports
tests/                   unit tests
fixtures/incidents/      recorded, anonymised incidents the agent investigates
spikes/                  week-1 framework spikes (PydanticAI vs LangGraph), throwaway
docs/superpowers/        design notes and implementation plans
```
