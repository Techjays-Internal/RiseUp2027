# Forkcast developer commands. Run `make help` to list them.
.DEFAULT_GOAL := help
.PHONY: help setup run test test-py test-web lint format cov check eval-offline eval eval-plates e2e screenshots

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

eval-plates: ## Regenerate the synthetic plate photos for the recognition eval (needs GEMINI_API_KEY)
	uv run python -m evals.make_plates

e2e: ## Live end-to-end smoke test in real Chrome (needs GEMINI_API_KEY; first: cd e2e && npm install)
	node e2e/live_smoke.mjs

screenshots: ## Re-take the README screenshots from a live session (same needs as e2e)
	node e2e/live_smoke.mjs --screenshots docs/images
