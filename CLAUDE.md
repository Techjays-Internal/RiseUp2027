# CLAUDE.md

Guidance for Claude Code (and any other agent) working in this repo.

## What this is

Medicine Buddy: an agent that takes a parent's medicine list in plain words, finds cheaper
Jan Aushadhi generics (same salt, strength and form), flags risky combinations and explains
them simply. Rise Up AI Bootcamp project: Week 1 frameworks, Week 2 harness, Week 3 evals.
Read `README.md` for the problem and `DECISIONS.md` for why things are the way they are.

## Layout

- `backend/medbuddy/`: the agent.
  - `graph.py`: LangGraph agent.
  - `tools.py`: tools and the `FinalAnswer` schema.
  - `prompts.py`: system prompt with rules R1–R8.
  - `trace.py`: JSONL tracer.
  - `api.py`: FastAPI app.
  - `cli.py`: headless entry point.
  - `raw_loop.py`: hand-written loop, kept for comparison.
- `backend/data/`: synthetic JSON data.
- `backend/evals/`: golden set and runner (see `EVALS.md`).
- `backend/tests/`: offline pytest.
- `frontend/`: React + Vite + TypeScript. Tests sit next to the files they test.
- `traces/`: one JSONL per run (git-ignored).
- `scripts/check_env.py`: checks the `.env` settings.

## Commands (from the repo root)

```bash
make setup        # backend/.venv + npm install
make test         # 37 backend + 16 frontend tests, offline, about 3 s
make agent MSG="Dad takes Telma 40 and Brufen 400"
make evals        # 17 golden cases against the real model, about 4 min
make api / make web
```

The model is reached through the bootcamp subAPI at `OPENAI_BASE_URL` (see `.env.example`).
It must be running for `agent`, `api`, `evals` and `check-env`; the tests never need it.

## Rules

- **Never give dose advice**, in prompts, code or examples. The agent must refuse
  start/stop/skip/double/change questions and always point to the doctor.
- **Keys live only in `.env`** (git-ignored). Never put a key, URL token or personal data in
  code, tests, traces or docs.
- **Synthetic or public data only.** Brand names are lookup keys; prices are illustrative.
- **Every rupee amount must come from a tool result.** The `prices_grounded` eval enforces it.
- **The subAPI rejects `temperature` and `max_tokens`**, and accepts text-only message content.
  Don't add sampling parameters.
- Every run must still produce a full trace (model calls, tool calls, tokens, latency).

## When you change things

- Run `make test` after every change. Run `make evals` (or `make evals ONLY=...`) after changing
  the prompt, tools, graph or data, and update `EVALS.md` with the new result.
- Adding a behaviour → add a golden case in `backend/evals/cases.json` and, where possible, an
  offline test.
- Changing a grader check → add a test in `backend/tests/test_grader.py` proving it can fail.
- Record any real choice in `DECISIONS.md` as a dated entry (`## YYYY-MM-DD: title`, with
  **Chosen** / **Why**).
- Keep explanations simple: the user of this app is a family member, not a clinician.
