# agent-forge · backend

FastAPI service that exposes the agent over HTTP. The agent itself lives in
`app/agent.py` and talks to an OpenAI-compatible endpoint — point it at
[subAPI](http://127.0.0.1:8787/v1) in dev so it runs on your Claude/Codex
subscription instead of a metered API key.

## Run

```sh
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

cp .env.example .env          # edit if your gateway/model differ
uvicorn app.main:app --reload --port 8000
```

- Health: http://localhost:8000/api/health
- Docs:   http://localhost:8000/docs

## Endpoints

Generic chat demo (original skeleton, unchanged):

| Method | Path          | Body                                  | Returns          |
| ------ | ------------- | ------------------------------------- | ---------------- |
| GET    | `/api/health` | —                                     | `{status,model}` |
| POST   | `/api/chat`   | `{ "messages": [{role, content}] }`   | `{ "reply" }`    |

Territory Coverage Agent (W1 project — `app/coverage/`), all requiring an
`X-User-Id` header (`MGR-001` for the Territory Manager, an `SO-0xx` id for
a Sales Officer — see `GET /api/coverage/demo-users` for the full list):

| Method | Path                                                   | Role              | Returns |
| ------ | ------------------------------------------------------- | ----------------- | ------- |
| GET    | `/api/coverage/demo-users`                               | —                 | demo login list |
| GET    | `/api/coverage/so/{so_id}/profile`                       | self or manager   | performance/training/assessments |
| GET    | `/api/coverage/manager/events`                           | manager           | absence events |
| GET    | `/api/coverage/manager/events/{event_id}/recommendation` | manager           | standard coverage report (cached unless `?refresh=true`) |
| POST   | `/api/coverage/manager/events/{event_id}/approve`        | manager           | resolves the event |
| POST   | `/api/coverage/manager/events/{event_id}/override?so_id=` | manager           | manually assigns a different SO |

## Where to build

`app/agent.py` is the generic chat skeleton. The actual W1 project is
`app/coverage/` — `graph.py` (LangGraph agent), `shortlist.py` (deterministic
scoring), `llm.py` (OpenAI call + validation), `report.py`/`notify.py`
(standard report + notification stub), `seed.py` (synthetic dataset). See
`../docs/framework-choice.md` and `../docs/ai-tools-evaluated.md` for the
reasoning behind it, and `app/coverage/data_dictionary.md` for the schema.

## Tests

```sh
python -m pytest tests/ -v
```

Fully offline — every LLM call is mocked (`tests/conftest.py`,
`tests/test_coverage_pipeline.py`). No network, no API key required.

## Evals

Labeled scenario dataset + harness scoring the agent's actual *decisions*
(not just that the pipeline runs) — see `evals/README.md`.

```sh
python -m evals.run_evals            # offline, mocked — runs anywhere
python -m evals.run_evals --live     # real OpenAI call, needs OPENAI_API_KEY
```
