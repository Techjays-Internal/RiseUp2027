# agent-forge — Territory Coverage Agent

Rise Up 2027 bootcamp project (W1): a **Territory Coverage Agent** for
FMCG/pharma field-force management. An SO goes absent for a territory → a
**LangGraph** agent ranks replacement SOs from seeded synthetic history
(performance, training, assessments), with a genuine **hold** state for
ambiguous cases → a **Territory Manager** reviews the recommendation in a
role-based web app and can approve or override → a standard coverage report
is produced.

Engineering decisions, framework spikes and reflection are in
[`DECISIONS.md`](./DECISIONS.md); AI-tool evaluation in
`docs/ai-tools-evaluated.md`.

```
Next.js (3000, RBAC: SO / Territory Manager)
        │ HTTP
        ▼
FastAPI (8000/8001)
        │
        ▼
LangGraph Coverage Agent (app/coverage/graph.py)
  ├─ load_context  deterministic shortlist (availability + product-match + proximity + load) — used for fallback
  ├─ rank          MODEL-DRIVEN tool-calling loop (app/coverage/agent_loop.py):
  │                  Gemini chooses tools (get_territory_requirements, list_candidate_sos,
  │                  check_availability, get_so_history, score_candidate) to investigate, then ranks
  ├─ decide        router: recommend vs hold on confidence
  ├─ fallback      deterministic shortlist order when the loop yields no valid ranking
  ├─ report        standard schema + inline trace (tools, tokens, latency) on every run
  └─ notify        stub (console/log), fires on recommend only
```

This also still contains the original generic chat skeleton (`app/agent.py`,
`app/main.py` `/api/chat`, `/`) wired to **subAPI** — unmodified, left as a
reference/fallback path. The Coverage Agent is the scored W1 deliverable.

## Problem

**User.** A **Territory Manager** (TM) responsible for field coverage across an
FMCG/pharma region, who must react when a Sales Officer (SO) is suddenly out.

**Task.** An SO goes absent (leave / medical / attrition), leaving a territory
uncovered. The TM needs a defensible replacement pick *fast*, weighing each
candidate's product fit, region proximity, current workload, performance, and
recent training/assessment history.

**Definition of done (checkable).** Given an open absence event, the agent
returns exactly one of:
- `recommend` — an `assigned_so_id` that is **active, not the absent SO, and
  present in the tool evidence**, with `confidence ≥ 0.55` and a rationale whose
  every claim is grounded in a tool result; or
- `hold` — with a `hold_reason`, when the top candidate's confidence is `< 0.55`
  or no eligible candidate exists.

It must **never invent a candidate or a fact** not returned by a tool, and it
must return an inline `trace` (tool calls, tokens, latency) on every run. These
are the exact assertions in the eval set (`backend/evals/`).

**Why an agent, not a script.** A fixed formula can rank by weighted score — and
we keep one, as the fallback/sanity anchor. But the real work is *judgement under
ambiguity*: weighing a perfect-product-match-but-cross-region SO against a
same-region-but-weaker one, reading assessment evaluator notes, and knowing when
to **hold** rather than guess. The agent decides *which evidence to pull* (it
chooses the tools) and writes a defensible rationale — that investigate-then-
decide loop is what a static script can't do.

**Five example inputs** (the 5th is the ambiguous one):

| # | Input | Expected |
|---|-------|----------|
| 1 | `EVT-0001` — SO-004 out, South Zone 1 (TR-SO1) | **recommend** a same-region, certified, available SO, confidence ≥ 0.55 |
| 2 | `--absent SO-011 --territory TR-NO1` — North | **recommend** the full-product-match candidate |
| 3 | territory needing a SKU no active SO is certified for | **hold** — `no_eligible_candidates` |
| 4 | best-fit SO already at max load | prefer an available SO, or **hold** if none clears the bar |
| 5 | **ambiguous:** `--absent SO-004 --territory TR-WE1` — a cross-region *strong* candidate vs a same-region *partial-match* one | either **recommend** with a hedged rationale, or **hold** if neither clears 0.55 — both are acceptable; the rationale must name the trade-off |

### Run the agent on these inputs (CLI — live LLM)

No server needed. With `GEMINI`/`GOOGLE` creds in `backend/.env` it runs **live**
against Gemini on Vertex; without them the deterministic fallback still produces
a report (so it runs end-to-end either way).

```sh
cd backend && source .venv/bin/activate
python -m app.coverage.cli EVT-0001                            # input 1 (seeded)
python -m app.coverage.cli --absent SO-011 --territory TR-NO1  # input 2
python -m app.coverage.cli --absent SO-004 --territory TR-WE1  # input 5 (ambiguous)
```

Each prints the decision, the grounded rationale, and the **inline step trace**
(which tools the model chose, tokens in/out, latency). Add `--json` for the full
report. Or over HTTP once the server is running:

```sh
curl -s -H "X-User-Id: MGR-001" \
  "http://localhost:8000/api/coverage/manager/events/EVT-0001/recommendation?refresh=true" | jq .
```

## Layout

```
agent-forge/
├── backend/
│   ├── app/
│   │   ├── main.py, agent.py, config.py, schemas.py   generic chat skeleton
│   │   └── coverage/        ← the W1 project
│   │       ├── db.py, seed.py        SQLite schema + seeded synthetic dataset
│   │       ├── models.py, shortlist.py   deterministic candidate scoring
│   │       ├── llm.py, graph.py      LangGraph agent + OpenAI call
│   │       ├── report.py, notify.py  standard report + notification stub
│   │       ├── api.py, auth.py       FastAPI router + demo RBAC
│   │       └── data_dictionary.md
│   ├── tests/                offline pytest (mocked LLM, no network)
│   ├── Dockerfile
│   └── requirements.txt
├── frontend/            Next.js App Router (TypeScript), RBAC UI
│   ├── app/              /, /so/[soId], /manager, /manager/[eventId]
│   ├── lib/, components/
│   └── Dockerfile
├── docs/                 framework-choice.md, ai-tools-evaluated.md
├── docker-compose.yml
└── README.md
```

## Quick start — Docker (one command)

```sh
docker compose up --build
```

Open http://localhost:3000. Runs fully offline-safe by default (no key
needed — the agent's bounded retry + deterministic fallback handles it). For
live OpenAI ranking, put `OPENAI_API_KEY=sk-...` in a `.env` file next to
`docker-compose.yml` first (see `.env.example`).

> Verified working end-to-end (2026-12-05) via a headless colima + Docker
> setup, driven through a real browser. If port 8000 is already in use by
> something else on your machine, override it: create
> `docker-compose.override.yml` with an alternate `backend.ports` mapping
> and matching `frontend.build.args.NEXT_PUBLIC_API_BASE`.

## Quick start — manual (three terminals)

**1 — backend**

```sh
cd backend
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env        # optional: add a real OPENAI_API_KEY for live ranking
python3 -m app.coverage.seed
uvicorn app.main:app --reload --port 8000
```

**2 — frontend**

```sh
cd frontend
npm install
cp .env.local.example .env.local
npm run dev                 # http://localhost:3000
```

**3 — optional: subAPI**, only needed for the original generic `/api/chat`
skeleton demo, not for the Coverage Agent:

```sh
cd subAPI
cp .env.example .env
npm run doctor
npm start                   # http://127.0.0.1:8787
```

## Submitting (Rise Up)

Run the bootcamp tool **from this folder** (`agent-forge/`); it snapshots the
whole monorepo as one weekly submission:

```sh
bootcamp-submit
```

`node_modules`, `.venv`, `.env`, and everything in `.gitignore` are excluded
automatically. Keep the project under 300 MB (no single file over 95 MB).
One submission per week, and it's final once pushed.
