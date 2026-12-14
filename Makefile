# Forkcast developer commands. Run `make help` to list them.
.DEFAULT_GOAL := help
.PHONY: help setup run test test-py test-web lint format cov check eval-offline eval eval-plates e2e screenshots \
	eval-dev eval-heldout gate swap weaken judge-agreement evals-week3-offline e2e-budget

help: ## List the commands
	@grep -E '^[a-z0-9-]+:.*## ' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*## "} {printf "  make %-12s %s\n", $$1, $$2}'

setup: ## Install Python dependencies with uv
	uv sync

run: ## Start the server on http://localhost:8000 (open it in Chrome)
	uv run python -m forkcast

test: test-py test-web ## Run every offline test

test-py: ## Python tests (no network, no API keys)
	uv run pytest -q

test-web: ## Browser helper tests (Node's built-in runner)
	node --test "tests/web/*.test.mjs"

lint: ## Lint and check formatting
	uv run ruff check .
	uv run ruff format --check .

format: ## Fix lint issues and format the code
	uv run ruff check --fix .
	uv run ruff format .

cov: ## Python tests with a coverage report
	uv run pytest -q --cov --cov-report=term

check: lint test ## Everything CI runs

eval-offline: ## Offline evals: FoodData Central matching + the agent golden set (no keys needed)
	uv run python -m evals.run matching
	uv run python -m evals.run agent

eval: ## All evals, including the live-model suites (needs GEMINI_API_KEY)
	uv run python -m evals.run all

# --- Week 3: the golden set run three times, the judge, the gate, the swap (see EVALS.md) ------
OFFLINE_OUT ?= $(or $(TMPDIR),/tmp)/forkcast-evals

eval-dev: ## Dev set, 3 runs, gemini-3.5-flash-lite + the LLM judge (needs GEMINI_API_KEY)
	uv run python -m evals.suite run --live --label dev

eval-heldout: ## Held-out set, 3 runs: report it, never tune on it (needs GEMINI_API_KEY)
	uv run python -m evals.suite run --live --split heldout --label heldout

gate: ## Regression gate: exit 1 when the dev set scores below evals/pass_bar.json (needs GEMINI_API_KEY)
	uv run python -m evals.suite gate --live $(if $(MODEL),--model $(MODEL),)

swap: ## Model swap: the same cases and judge on the current and the swap model, side by side
	uv run python -m evals.suite swap --live $(if $(SWAP),--swap $(SWAP),)

weaken: ## Do the evals catch a weakened agent? (no tool, a bare prompt, a smaller model)
	uv run python -m evals.suite weaken --live

judge-agreement: ## The LLM judge against the hand labels: accuracy, Cohen's kappa, every disagreement
	uv run python -m evals.suite agreement --live

evals-week3-offline: ## Week 3's whole pipeline with no key: the stand-in model and the rule-based judge
	uv run python -m evals.suite gate --runs 1 --out $(OFFLINE_OUT) --traces $(OFFLINE_OUT)/traces
	uv run python -m evals.suite weaken --runs 1 --out $(OFFLINE_OUT) --traces $(OFFLINE_OUT)/traces
	uv run python -m evals.suite run --split heldout --runs 1 --out $(OFFLINE_OUT) --traces $(OFFLINE_OUT)/traces
	@echo "(held-out, keyless: the stand-in model has rules for the dev cases only, so FAIL here is expected; EVALS.md, How to run it)"
	uv run python -m evals.suite agreement --out $(OFFLINE_OUT)

eval-plates: ## Regenerate the synthetic plate photos for the recognition eval (needs GEMINI_API_KEY)
	uv run python -m evals.make_plates

e2e: ## Live end-to-end smoke test in real Chrome (needs GEMINI_API_KEY; first: cd e2e && npm install)
	node e2e/live_smoke.mjs

e2e-budget: ## Live: a session capped at 30 s says goodbye, plays it out, ends; measures camera tokens
	E2E_FLOWS=budget FORKCAST_MAX_SESSION_MINUTES=0.5 node e2e/live_smoke.mjs

screenshots: ## Re-take the README screenshots from a live session (same needs as e2e)
	node e2e/live_smoke.mjs --screenshots docs/images
