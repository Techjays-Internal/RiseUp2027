# agent-forge — Territory Coverage Agent

Rise Up 2027 bootcamp project (W1): a **Territory Coverage Agent** for
FMCG/pharma field-force management. An SO goes absent for a territory → a
**LangGraph** agent ranks replacement SOs from seeded synthetic history
(performance, training, assessments), with a genuine **hold** state for
ambiguous cases → a **Territory Manager** reviews the recommendation in a
role-based web app and can approve or override → a standard coverage report
is produced.

Full product context: see `../PRD.md` and `../WEEK1-PLAN.md` at the repo
root, and `docs/framework-choice.md` / `docs/ai-tools-evaluated.md` for the
engineering/design reasoning.

```
Next.js (3000, RBAC: SO / Territory Manager)
        │ HTTP
        ▼
FastAPI (8000)
        │
        ▼
LangGraph Coverage Agent (app/coverage/graph.py)
  ├─ shortlist   deterministic Python (availability + product-match + proximity + load)
  ├─ rank        real OpenAI call (gpt-4o-mini), bounded retry
  ├─ decide      router: recommend vs hold on confidence
  ├─ report      standard schema, every territory/event
  └─ notify      stub (console/log), fires on recommend only
```

This also still contains the original generic chat skeleton (`app/agent.py`,
`app/main.py` `/api/chat`, `/`) wired to **subAPI** — unmodified, left as a
reference/fallback path. The Coverage Agent is the scored W1 deliverable.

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
