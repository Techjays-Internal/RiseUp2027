# Telltale build targets. See CLAUDE.md section 8.
#   make test M=M00     tests for one build module
#   make lint           ruff lint + format check
#   make check          lint + all module tests
#   make demo-M00       module demo
#   make up / down      docker compose (deploy/docker-compose.yml)

M ?=
MARKS ?= not sandbox and not slow
COMPOSE := docker compose -f deploy/docker-compose.yml

.PHONY: setup check lint format test test-all schemas fixtures fixtures-validate up down evals evals-fast evals-heldout evals-doc demo dashboard-build models

check: lint test-all

# One-time machine setup: pinned semgrep as an isolated tool (its OpenTelemetry pins clash
# with the workspace; DECISIONS.md "M07 merge"), and the pre-commit hook.
SEMGREP_VERSION := 1.188.0
setup:
	uv sync
	uv tool install semgrep==$(SEMGREP_VERSION)
	uv run pre-commit install
	npm ci --prefix dashboard --no-audit --no-fund

lint:
	uv run ruff check .
	uv run ruff format --check .

format:
	uv run ruff check --fix .
	uv run ruff format .

test:
	@uv run python scripts/test_module.py "$(M)" -m "$(MARKS)"

test-all:
	@uv run python scripts/test_module.py --all -m "$(MARKS)"

schemas:
	uv run python -m telltale_core.export_schemas

fixtures:
	uv run python fixtures/otlp/make_fixtures.py

fixtures-validate:
	uv run python fixtures/otlp/make_fixtures.py --validate

up:
	@mkdir -p deploy/data/collector && chmod 777 deploy/data/collector  # collector runs as non-root
	@uv run python scripts/ensure_env.py
	$(COMPOSE) --env-file .env up -d --build otel-collector litellm-proxy
	@uv run python scripts/wait_for_http.py http://localhost:13133/ 30
	@uv run python scripts/wait_for_http.py http://localhost:4000/health/liveliness 90

down:
	$(COMPOSE) down

# Module demos: each module adds scripts/demo_mxx.sh (no Makefile edits needed).
demo-M%:
	@script=scripts/demo_m$*.sh; \
	if [ -x "$$script" ]; then "$$script"; \
	else echo "make demo-M$*: not implemented in this build yet (add $$script)"; exit 2; fi

# Follow-up module demos (H01 …): scripts/demo_hxx.sh
demo-H%:
	@script=scripts/demo_h$*.sh; \
	if [ -x "$$script" ]; then "$$script"; \
	else echo "make demo-H$*: not implemented in this build yet (add $$script)"; exit 2; fi

# Agent-eval module demos (E01 …): scripts/demo_exx.sh
demo-E%:
	@script=scripts/demo_e$*.sh; \
	if [ -x "$$script" ]; then "$$script"; \
	else echo "make demo-E$*: not implemented in this build yet (add $$script)"; exit 2; fi

# Demo-experience module demos (D01 …): scripts/demo_dxx.sh
demo-D%:
	@script=scripts/demo_d$*.sh; \
	if [ -x "$$script" ]; then "$$script"; \
	else echo "make demo-D$*: not implemented in this build yet (add $$script)"; exit 2; fi

evals:  ## full dev evals (M14); scorecard in evals/results/<date>/
	uv run python evals/run.py

evals-fast:  ## CI subset of the dev evals
	uv run python evals/run.py --fast

evals-heldout:  ## held-out sets: once per release, every use is logged
	uv run python evals/run.py --heldout

evals-doc:  ## regenerate EVALS.md from the latest scorecards (M14-T06)
	uv run python -m telltale_evals.evalsdoc

# One-command demo (M13, DECISIONS.md M13-Q2): Docker runs the collector, proxy and target
# sandboxes; the server, scanner and decision model run on the host. Exits non-zero with a
# clear message when Docker isn't running. Evaluators without a browser:
#   uv run telltale demo all --mode replay --headless
demo:
	@uv run telltale demo check-docker
	@$(MAKE) --no-print-directory up
	@$(MAKE) --no-print-directory dashboard-build
	@uv run telltale demo start

dashboard-build:  ## dashboard production build into server/static (npm ci on first use)
	@cd dashboard && { [ -d node_modules ] || npm ci --no-audit --no-fund; } && npm run build

models:  ## decision model files (M13-Q4): ModernBERT-base, interim classifier, trained model
	uv run telltale demo models
