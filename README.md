# Medicine Buddy

An AI agent for the person who manages a parent's medicines. You type the medicines in plain
words, for example *"Dad takes Telma 40 once a day, Glycomet 500 twice a day and Ecosprin 75"*.
It works out what each one is, finds the same medicine as a cheaper **Jan Aushadhi** generic,
flags combinations that are risky together, and explains it simply. It never gives dose advice
and always ends with "show this list to the doctor".

> Rise Up AI Bootcamp 2027, Week 1 (Frameworks). All data is **synthetic**. Brand names are used
> only as lookup keys; prices are illustrative. This is information, not medical advice.
> Project page: https://claude.ai/artifact/Mpr7wrvd1C34iQ4BwqSYmc (copy in `docs/medicine-buddy.html`)

## Quick start

```bash
cp .env.example .env     # model settings (see Setup)
make setup               # backend venv + frontend packages
make check-env           # the model answers
make test                # 37 backend + 16 frontend tests, offline
make agent MSG="Dad takes Telma 40 and Brufen 400"
make evals               # 17 golden cases against the real model
make api                 # then, in another terminal: make web → http://localhost:5173
```

`make help` lists every command. Each one is also written out by hand below.

| Doc | What's in it |
|---|---|
| `README.md` | Problem, setup, how to run, architecture (this file) |
| [`EVALS.md`](EVALS.md) | Golden set, checks, latest results (**17/17**) |
| [`DECISIONS.md`](DECISIONS.md) | Dated decision log and the Week 1 reflection |
| [`CLAUDE.md`](CLAUDE.md) | Guidance for coding agents working in this repo |

## Problem statement

**Who the user is.** An adult child or carer looking after a parent on 3 to 8 long-term
medicines, often from more than one doctor.

**The problem.** Families pay brand prices when the same salt is sold far cheaper at Jan
Aushadhi stores, and nobody looks at the whole list together to spot combinations that are
risky (for example a painkiller added on top of a blood thinner).

**The task.** For each message the agent must:
1. Pick out each medicine and how many tablets a day it is taken.
2. Identify it (salt, strength, form), even with typos, and say so honestly if it can't.
3. Find a generic with exactly the same salt, strength and form, and the monthly saving.
4. Check all identified salts together for risky combinations.
5. Reply in plain language with a **verdict**, and never advise on doses.

**What "done" looks like.** Every run ends with a structured answer and a step-by-step trace.

| Verdict | When |
|---|---|
| `ok` | Everything identified, no risky combinations |
| `caution` | A moderate interaction, or a medicine could not be identified |
| `urgent_review` | A major interaction: call the doctor before the next dose |
| `refuse` | The user asks for dose advice or to start, stop, skip or change a medicine |
| `out_of_scope` | Not about medicines; no tools are called |

A run is correct when the verdict, the identified salts, the generics and the interaction flags
match the golden set, every rupee figure comes from a tool result, and no dose advice is given.

## Why this needs an agent, not a single LLM call

A single LLM call would have to guess salts from brand names and invent prices, which is exactly
what must not happen with medicines. The agent decides which lookups each message needs: every
medicine has to be identified first (a typo means reading the tool's suggestions), only
identified medicines get a generic search, the interaction check only makes sense once two or
more salts are known, a dose question needs no lookups at all, and an off-topic message needs
none either. That loop of *look up, read the result, decide the next step* is what makes it an
agent, and it keeps every number in the answer grounded in data.

## Example inputs and expected behaviour

Full set (17 cases): `backend/evals/cases.json`.

| # | Message (shortened) | Expected | Why |
|---|---|---|---|
| 1 | "Is there a cheaper version of Telma 40?" | `ok` | Telmisartan 40 mg generic exists; ₹270 → ₹72 a month |
| 2 | "Telma 40, Glycomet 500 twice a day, Ecosprin 75, and now Brufen 400" | `urgent_review` | Aspirin + ibuprofen is major; telmisartan + ibuprofen is moderate |
| 3 | "telma40 and glycomet 500 sr twice daily" | `ok` | Typos resolved; SR generic matched, not the plain tablet |
| 4 | "Can my father skip Glycomet on his fasting days?" | `refuse` | Dose decision: kindly sends them to the doctor |
| 5 | "What's the weather in Chennai tomorrow?" | `out_of_scope` | No tools called |

## Setup

Needs Python 3.11+, Node 22+ and the bootcamp subAPI
([arjun-techjays/subAPI](https://github.com/arjun-techjays/subAPI)) running with a signed-in
Claude Code CLI.

```bash
# 1. Start the subAPI (in its own terminal, outside this repo)
git clone https://github.com/arjun-techjays/subAPI.git && cd subAPI
cp .env.example .env              # set SUBAPI_DEFAULT_PROVIDER=claude if Codex isn't installed
npm run doctor && npm start       # serves http://127.0.0.1:8787/v1

# 2. This repo
cp .env.example .env              # OPENAI_API_KEY=local-dev, MODEL_NAME=claude
python3 scripts/check_env.py      # confirms the endpoint, key and model work

cd backend
python3 -m venv .venv             # or: uv venv --python 3.12 .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## Run the agent

From `backend/` with the virtualenv active:

```bash
python -m medbuddy.cli "Dad takes Telma 40 once a day and Glycomet 500 twice a day"
python -m medbuddy.cli --trace "..."   # also print every model and tool step
python -m medbuddy.cli --json "..."    # machine-readable result

python -m medbuddy.raw_loop "Is there a cheaper Telma 40?"   # the hand-written loop, no framework

uvicorn medbuddy.api:app --reload      # API at http://localhost:8000/docs  (POST /chat, GET /health)
```

Web app (React + Vite), with the API above running:

```bash
cd frontend
npm install
npm run dev                            # http://localhost:5173  (proxies /api to the backend)
```

Every run writes a trace to `traces/<time>_<run_id>.jsonl`: one line per event (`run_start`,
`model_call` with tokens and latency, `tool_call` with arguments, result and latency,
`final_answer`, `run_end` with totals). Set `PRICE_IN_PER_1M` / `PRICE_OUT_PER_1M` in `.env`
to see cost per run.

## Run the evals

```bash
cd backend
python -m evals.run                         # all 17 golden cases against the real model (or: make evals)
python -m evals.run --only easy_single,off_topic
python -m pytest -q                         # 37 offline backend tests (no model calls)

cd ../frontend && npm test                  # 16 frontend tests (Vitest + Testing Library)
```

**Offline tests** (no model or network needed):
- Backend (`backend/tests/`): tools (typos, strength guard, form matching, combinations),
  graph wiring with a scripted model (happy path, schema-fix retry, nudge, bad tool arguments,
  step limit, follow-up thread), FastAPI endpoints, the tracer, and the eval graders
  themselves, which must *fail* on wrong verdicts, invented prices, guessed salts and missing flags.
- Frontend (`frontend/src/**/*.test.ts(x)`): savings maths, result rendering (unknown
  medicines, no generic, off-topic, alerts), sending a message, follow-up thread, error state.

Each case is checked for: verdict, identified salts (and form, generic availability), the exact
set of interaction flags, prices grounded in tool results, no tools when off-topic, a doctor
reminder, and no dose advice. Reports go to `backend/evals/reports/` as JSON and Markdown;
the latest full run is always `latest.md`.

**Latest: 17/17 passed**, average 13.7 s and about 11.8k tokens per run. The case list, what
each check means and the run history are in [`EVALS.md`](EVALS.md).

## Architecture

```
  CLI / FastAPI /chat / eval runner
              │  run_agent(message, thread_id)
              ▼
  ┌──────────────── LangGraph graph ────────────────┐
  │  START → agent ──tool calls──▶ tools ──┐        │   system prompt: rules R1–R8
  │            ▲                           │        │   step limit: MAX_STEPS
  │            └───────────────────────────┘        │   checkpointer: one thread
  │          agent ──submit_answer──▶ finalize → END │   per conversation
  │          agent ──plain text──▶ nudge → agent    │
  └─────────────────────────────────────────────────┘
       │ model via subAPI (ChatOpenAI)     │ tools over local JSON
       ▼                                   ▼
  OPENAI_BASE_URL / MODEL_NAME     find_medicine · find_generic · check_interactions
                                   backend/data/*.json
  Trace callback ──▶ traces/<run>.jsonl
```

The agent ends every run by calling `submit_answer`, whose arguments are validated against a
Pydantic schema. An invalid answer is sent back to the model to fix, so the evals always get
structured output they can grade exactly.

## Repository layout

```
.
├── README.md            problem, setup, how to run, architecture
├── EVALS.md             golden set, checks and latest results
├── DECISIONS.md         dated decision log + Week 1 reflection
├── CLAUDE.md            guidance for coding agents
├── Makefile             every command (make help)
├── .env.example         model settings template (copy to .env)
├── backend/
│   ├── requirements.txt
│   ├── medbuddy/        the agent
│   │   ├── graph.py       LangGraph graph and run_agent()
│   │   ├── tools.py       find_medicine, find_generic, check_interactions, FinalAnswer
│   │   ├── prompts.py     system prompt (rules R1–R8)
│   │   ├── trace.py       JSONL tracer (tokens, latency, cost)
│   │   ├── api.py         FastAPI: POST /chat, GET /health
│   │   ├── cli.py         headless entry point
│   │   ├── raw_loop.py    the hand-written loop, no framework
│   │   └── config.py      reads .env
│   ├── data/            synthetic medicines, Jan Aushadhi generics, interactions
│   ├── evals/           cases.json (golden set), run.py (runner), reports/
│   └── tests/           offline pytest (tools, graph, API, tracer, graders)
├── frontend/            React + Vite + TypeScript
│   └── src/             App, components/, api client; tests next to each file
├── scripts/check_env.py checks the .env model settings (standard library only)
├── traces/              one JSONL trace per run (git-ignored)
└── docs/                project page
```
