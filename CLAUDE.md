# Production Incident Investigation Agent

RiseUp 2027 engineering bootcamp project (3 weeks: frameworks → harness → evals).
An agent that investigates a production incident read-only and returns an
evidence-backed root-cause report. Problem statement, examples and setup are in
`README.md`; every decision and the reason for it is in `DECISIONS.md`.

## Bootcamp rules that shape the work
- README.md: problem, setup, how to run the agent and the evals.
- DECISIONS.md: add a dated entry for every real choice (options, trade-offs, why).
- Every run must produce a step-by-step trace (model calls, tool calls, tokens, latency).
- Keys live in `.env`, never in code. The evaluator copies `.env` and runs the
  agent on its own machine, so evals must not depend on anything outside the repo.
- Friday 6 PM IST: run `bootcamp-submit` (script not shared yet; expected by Friday).
- Week 1: raw loop (done), pick a framework (Wednesday: shortlist 3, spike top 2
  for ≤2 h each), rebuild with 2-3 tools, 10-15 eval cases, pass/fail runner.
- Week 2: tool input validation, timeouts/retries, errors the model can act on,
  context management, loop detection, step/cost caps, confirmation for writes,
  a prompt-injection test through a tool result, 25+ eval cases.
- Week 3: 50+ cases (dev/held-out split), LLM judge with measured agreement,
  trajectory checks, 3 runs for variance, prove the evals fail on a weakened agent.

## Layout
- `run.py`: investigate one incident; prints steps + report; trace → `traces/`.
- `incident_agent/llm.py`: one OpenAI-compatible client; `LLM_BACKEND` = `subapi` | `gemini`.
- `incident_agent/loop.py`: the raw loop (no framework), `max_steps` cap, final forced report.
- `incident_agent/tools.py`: read-only tools `query_logs`, `get_service_status` over a fixture.
- `evals/run_evals.py`: runs every fixture with `expected.json`, code-based grading;
  results → `runs/evals-<time>/summary.json` + `<case>.json`; `--regrade <folder>` re-grades
  saved reports without model calls.
- `scripts/make_synthetic_fixtures.py`: generates the 5 synthetic incidents (deterministic).
- `scripts/record_incident.py`: anonymises a Cloud Logging export into a fixture.
- `scripts/check_llm.py`: checks the backend answers, including a tool call.
- `fixtures/incidents/<id>/`: report.txt, system.md, service.json, deploys.json,
  logs.jsonl, expected.json (answer key; the agent never reads it).

## Commands
```sh
.venv/bin/python -m pytest -q                          # unit tests (no network)
.venv/bin/python scripts/check_llm.py                  # backend smoke test
.venv/bin/python run.py fixtures/incidents/worker-hang
.venv/bin/python evals/run_evals.py                    # all eval cases
.venv/bin/python evals/run_evals.py --regrade runs/evals-<time>/
.venv/bin/python scripts/make_synthetic_fixtures.py    # regenerate fixtures
```

## Model backends
- `LLM_BACKEND=subapi` (used so far): local SubAPI gateway at
  `http://127.0.0.1:8787/v1`, cloned in `~/tj-product/subAPI`; start it with
  `cd ~/tj-product/subAPI && npm start` (Claude Code is signed in; Codex is not
  installed). Runs on the Claude subscription allowance; no retries (SubAPI asks).
  Tool calls are emulated and argument schemas are not validated by SubAPI.
- `LLM_BACKEND=gemini`: Google's OpenAI-compatible endpoint (beta) with
  `GEMINI_API_KEY`, `GEMINI_MODEL`. The bootcamp Gemini key has not arrived yet.
  The `.env` in this folder holds a Gemini key of unknown origin: do not make
  Gemini calls without the user asking.
- Pass `LLM_BACKEND=subapi` explicitly on the command line if unsure what `.env` says.

## Data rules
- Only synthetic data goes into git. `fixtures/incidents/worker-hang-2026-11/` is
  anonymised real production data (HireFinch, Nov 2026) and is gitignored until
  the user confirms sharing company data in this personal repo is allowed.
- Never add real names, emails, tokens, company domains or company code to the repo.
- Do not read `.env`.

## Status (2026-12-04, end of week 1)
- Week 1 done except `bootcamp-submit` (script not shared yet) and booking office hours (user).
- Agent on **PydanticAI** (`pydantic-ai-slim[openai]==2.78.0`, needs `openai>=3.50,<4`);
  `AGENT_LOOP=pydantic|raw` switches loops (`incident_agent/runner.py`). Three tools:
  `query_logs`, `get_service_status`, `get_queue_status` (`queue.json`, derived from logs).
- 12 synthetic eval cases; eval folders `runs/evals-<time>-<backend>-<loop>/`.
  Latest (PydanticAI): SubAPI 11/12 (`070853`), Gemini 10/12 (`071102`); remaining failures are
  keyword-grader false alarms. Gemini calls are allowed when the user asks (they asked 12-04).
- Guards in both loops: step cap + one guarded forced report, argument checks, result cap,
  empty/blank/"No such tool available" replies re-asked, old results shortened.
- Branches: `main-backup` = main before Thursday; `backup/before-drop-02afe02` = original early history.
- Learning docs (gitignored .docx in repo root): Agentic-Frameworks-Glossary, Issues-and-Fixes-Log.
- Next (week 2): harden tools (timeouts/retries), loop detection, cost caps, confirmation for
  writes, prompt-injection test, 25+ cases; fix deferred review minors (see DECISIONS.md).

## Working conventions
- The user wants plain, simple explanations with examples.
- Commit messages end with the Co-Authored-By line used in this repo's history.
- Ask before pushing anything new or making paid model calls beyond the user's request.
