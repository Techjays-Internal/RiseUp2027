# Run `make` or `make help` to list the targets.
.DEFAULT_GOAL := help
.PHONY: help install generate check check-backend check-frontend format \
        test temporal api worker web up up-tracing down data data-raw agent \
        evals

help: ## List the targets
	@grep -E '^[a-z-]+:.*## ' $(MAKEFILE_LIST) | \
		awk 'BEGIN {FS = ":.*## "} {printf "  %-16s %s\n", $$1, $$2}'

# --- Setup --------------------------------------------------------------------

install: ## Install backend and frontend dependencies
	cd backend && uv sync
	cd frontend && pnpm install

generate: ## Rebuild the typed API client from the backend's routes
	cd backend && uv run python scripts/export_openapi.py ../frontend/openapi.json
	cd frontend && pnpm run generate

# --- Data (see data/mailbox/SLICE.md) -----------------------------------------

ENRON_URL := https://www.cs.cmu.edu/~enron/enron_mail_20150507.tar.gz
ENRON_TAR := data/raw/enron_mail_20150507.tar.gz
ENRON_MAILBOXES := mann-k germany-c shackleton-s kitchen-l taylor-m farmer-d

data-raw: ## Download the Enron corpus (443 MB) into the ignored data/raw/
	mkdir -p data/raw
	test -f $(ENRON_TAR) || curl -fL --retry 3 -o $(ENRON_TAR) $(ENRON_URL)
	tar -xzf $(ENRON_TAR) -C data/raw --no-same-owner \
		$(addprefix maildir/,$(ENRON_MAILBOXES))

data: ## Rebuild data/mailbox/messages.jsonl from data/raw/
	cd backend && uv run python -I scripts/build_enron_slice.py

# --- Checks -------------------------------------------------------------------

check: check-backend check-frontend ## Run every check (do this before committing)

check-backend: ## Format, lint, types, layer rules, tests
	cd backend && uv run ruff format --check .
	cd backend && uv run ruff check .
	cd backend && uv run pyright
	cd backend && uv run lint-imports
	cd backend && uv run pytest

check-frontend: generate ## Lint, types, production build
	cd frontend && pnpm run check

format: ## Auto-format and auto-fix both sides
	cd backend && uv run ruff format .
	cd backend && uv run ruff check --fix .
	cd frontend && pnpm run format

test: ## Run backend tests only
	cd backend && uv run pytest

# --- The agent (needs only the model: Ollama, or LLM_MODEL=test) --------------
# make agent CASE=A1                          a case from the answer key
# make agent TRIGGER=m-80a445803f GOAL="..."  a message id (as_of = its time)
# make agent TRIGGER="free text" AS_OF=2002-06-10

agent: ## Run one trigger: TRIGGER="text or message id" [GOAL= AS_OF=] or CASE=A1
	cd backend && PYDANTIC_AI_NO_BANNER=1 uv run python -m \
		utility_driven_rag_agent.agent_cli \
		$(if $(CASE),--case "$(CASE)") $(if $(GOAL),--goal "$(GOAL)") \
		$(if $(AS_OF),--as-of "$(AS_OF)") $(if $(TRIGGER),-- "$(TRIGGER)")

# --- The evals (see evals/cases.jsonl) ----------------------------------------
# make evals              every case of the golden set
# make evals CASE=A1      one case

evals: ## Run the golden set through the agent: pass or fail per case
	cd backend && PYDANTIC_AI_NO_BANNER=1 uv run python scripts/run_evals.py \
		$(if $(CASE),--case "$(CASE)")

# --- Run locally (one terminal each, in this order) ---------------------------

temporal: ## 1. Temporal dev server (gRPC :7233, UI http://localhost:8233)
	cd backend && uv run python scripts/dev_temporal.py

worker: ## 2. Temporal worker
	cd backend && uv run worker

api: ## 3. FastAPI with auto-reload (http://localhost:8000/docs)
	cd backend && uv run uvicorn utility_driven_rag_agent.api:create_app \
		--factory --reload --reload-dir src

web: ## 4. Vite dev server (http://localhost:5173)
	cd frontend && pnpm run dev

# --- Run in Docker ------------------------------------------------------------

up: ## Build and start everything (http://localhost:8080)
	docker compose up --build

up-tracing: ## Same, plus Jaeger for traces (http://localhost:16686)
	COMPOSE_TRACES_ENDPOINT=http://jaeger:4318/v1/traces \
		docker compose --profile tracing up --build

down: ## Stop everything
	docker compose --profile tracing down
