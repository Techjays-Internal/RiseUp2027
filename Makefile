# Medicine Buddy: every common command, run from the repo root.
# The subAPI (or another OpenAI-compatible endpoint in .env) must be running for
# check-env, agent, api and evals. The tests never call the model.

PYTHON ?= python3
VENV   := backend/.venv/bin
MSG    ?= Dad takes Telma 40 once a day and Glycomet 500 twice a day

.PHONY: help setup check-env agent raw api web test test-backend test-frontend evals

help:           ## list the commands
	@grep -E '^[a-z-]+:.*## ' $(MAKEFILE_LIST) | awk -F':.*## ' '{printf "  make %-14s %s\n", $$1, $$2}'

setup:          ## create backend/.venv and install backend + frontend dependencies
	cd backend && $(PYTHON) -m venv .venv && .venv/bin/pip install -r requirements.txt
	cd frontend && npm install

check-env:      ## confirm the .env endpoint, key and model work
	$(PYTHON) scripts/check_env.py

agent:          ## run the LangGraph agent once with a trace: make agent MSG="..."
	cd backend && .venv/bin/python -m medbuddy.cli --trace "$(MSG)"

raw:            ## run the hand-written loop (no framework): make raw MSG="..."
	cd backend && .venv/bin/python -m medbuddy.raw_loop "$(MSG)"

api:            ## start the FastAPI backend on http://localhost:8000
	cd backend && .venv/bin/uvicorn medbuddy.api:app --reload --port 8000

web:            ## start the React app on http://localhost:5173 (needs `make api`)
	cd frontend && npm run dev

test: test-backend test-frontend  ## all offline tests

test-backend:   ## pytest, no model calls
	cd backend && .venv/bin/python -m pytest -q

test-frontend:  ## Vitest + Testing Library
	cd frontend && npm test

evals:          ## golden set against the real model: make evals [ONLY=easy_single,off_topic]
	cd backend && .venv/bin/python -m evals.run $(if $(ONLY),--only $(ONLY))
