# Week 2 LLMOps pipeline targets, included from the root Makefile (run from the repository root).
# `make llmops-help` lists them. Fresh machine: make llmops-setup && make llmops

LLMOPS_VENV   ?= $(HOME)/.cache/infra-pilot/llmops-venv
LLMOPS_PY     ?= $(LLMOPS_VENV)/bin/python
LLMOPS_BENCH  ?= aws-hardened
LLMOPS_MODELS ?= qwen2.5-0.5b qwen2.5-1.5b qwen3-1.7b
LLMOPS_DIR    := llmops
LLMOPS_PIPE   := llmops/pipeline
export LLMOPS_VENV

.PHONY: llmops llmops-help llmops-setup llmops-data llmops-baselines llmops-train llmops-smoke llmops-hosted \
        llmops-hosted-gemini llmops-report llmops-bench-report llmops-bench-matrix llmops-cold-start llmops-cost llmops-test llmops-lint llmops-check

llmops: ## Whole Week 2 pipeline in order: data -> baselines -> train/convert/score -> hosted -> report
	$(MAKE) llmops-data
	$(MAKE) llmops-baselines
	$(MAKE) llmops-train
	$(MAKE) llmops-hosted
	$(MAKE) llmops-report

llmops-help: ## List the LLMOps targets
	@grep -E '^llmops[a-z-]*:.*## ' "$(LLMOPS_DIR)/llmops.mk" | sed -E 's/:.*## /\t/' | awk -F'\t' '{printf "  %-22s %s\n", $$1, $$2}'

llmops-setup: ## Create the venv, install pinned requirements, check out llama.cpp b13004, check llama-server/quantize
	./$(LLMOPS_DIR)/setup.sh

llmops-data: ## Download the pinned dataset revisions, dedupe, check labels and leakage -> llmops/data/
	cd "$(LLMOPS_PIPE)" && "$(LLMOPS_PY)" prepare.py

llmops-baselines: ## Majority-class and TF-IDF + logistic regression baselines -> results/baseline-*.json
	cd "$(LLMOPS_PIPE)" && "$(LLMOPS_PY)" baselines.py

llmops-train: ## Apple Silicon: LoRA fine-tune, merge, GGUF f16 + Q4_K_M, score base/ft on both test sets (LLMOPS_MODELS=...)
	cd "$(LLMOPS_PIPE)" && MODELS="$(LLMOPS_MODELS)" ./run_local_pipeline.sh

llmops-smoke: ## 20-step training run on 50 examples (pipeline check, about a minute; writes to llmops/work/ only)
	cd "$(LLMOPS_PIPE)" && "$(LLMOPS_PY)" train.py --model qwen2.5-0.5b --smoke

llmops-hosted: ## Score the hosted Bedrock models (needs AWS credentials; costs a few cents)
	cd "$(LLMOPS_PIPE)" && ./run_hosted.sh

llmops-hosted-gemini: ## Score Gemini 3.8 Flash via the Gemini API (GEMINI_SECRET_PROJECT=<gcp project> or GEMINI_API_KEY; well under $1)
	cd "$(LLMOPS_PIPE)" && ./run_gemini.sh

llmops-report: ## Comparison tables (CI, McNemar vs best and vs deployed) -> results/comparison.md
	cd "$(LLMOPS_PIPE)" && "$(LLMOPS_PY)" report.py >/dev/null && echo "wrote llmops/results/comparison.md"

llmops-bench-report: ## Live benchmark table from results/bench-$(LLMOPS_BENCH)*.json -> results/live-benchmark-hardened.md
	cd "$(LLMOPS_PIPE)" && "$(LLMOPS_PY)" bench_report.py --bench $(LLMOPS_BENCH) --out ../results/live-benchmark-hardened.md >/dev/null

LLMOPS_GATEWAY_URL     ?=
LLMOPS_MATRIX_LEVELS   ?= 1,4,8
LLMOPS_MATRIX_REQUESTS ?= 120
LLMOPS_MATRIX_LABEL    ?= aws-matrix

llmops-bench-matrix: ## Every gateway model at the same concurrency (1,4,8) and prompts -> results/bench-matrix-*.md (LLMOPS_GATEWAY_URL=http://<alb>/v1, LITELLM_MASTER_KEY exported)
	@test -n "$(LLMOPS_GATEWAY_URL)" || (echo "set LLMOPS_GATEWAY_URL=http://<alb>/v1 and export LITELLM_MASTER_KEY"; exit 2)
	cd "$(LLMOPS_PIPE)" && "$(LLMOPS_PY)" bench_matrix.py --base-url "$(LLMOPS_GATEWAY_URL)" --api-key-env LITELLM_MASTER_KEY \
	  --levels $(LLMOPS_MATRIX_LEVELS) --requests $(LLMOPS_MATRIX_REQUESTS) --gap-seconds 65 --label $(LLMOPS_MATRIX_LABEL) --put-metrics

llmops-cold-start: ## Dev stack only: cold start of the model (0->1, to first token) and gateway (N->N+1, to healthy), 3 runs each -> results/cold-start-*.json
	@test -n "$(LLMOPS_GATEWAY_URL)" || (echo "set LLMOPS_GATEWAY_URL=http://<alb>/v1 and export LITELLM_MASTER_KEY"; exit 2)
	cd "$(LLMOPS_PIPE)" && "$(LLMOPS_PY)" cold_start.py --service model --base-url "$(LLMOPS_GATEWAY_URL)" --i-own-this-dev-stack --repeat 3
	cd "$(LLMOPS_PIPE)" && "$(LLMOPS_PY)" cold_start.py --service gateway --i-own-this-dev-stack --repeat 3

llmops-cost: ## Cost per request and break-even from the live benchmark (LLMOPS_BENCH=aws-hardened) -> results/cost.*
	cd "$(LLMOPS_PIPE)" && "$(LLMOPS_PY)" cost.py --bench $(LLMOPS_BENCH) >/dev/null && echo "wrote llmops/results/cost.md, cost.json, cost-*.png"

LLMOPS_TEST_VENV ?= $(LLMOPS_DIR)/.venv-test
# Use the full pipeline venv when it has the test dependencies; otherwise a light test venv
# built from requirements-test.txt (no MLX, torch or GPU), so the tests run on any machine.
LLMOPS_TEST_PY = $(shell if "$(LLMOPS_PY)" -c "import pytest, sklearn, datasets" >/dev/null 2>&1; then echo "$(LLMOPS_PY)"; else echo "$(LLMOPS_TEST_VENV)/bin/python"; fi)

llmops-test-venv: ## Build the light test venv (llmops/.venv-test) when the pipeline venv is missing
	@if [ "$(LLMOPS_TEST_PY)" = "$(LLMOPS_TEST_VENV)/bin/python" ] && [ ! -x "$(LLMOPS_TEST_VENV)/bin/pytest" ]; then \
	  py=$$(command -v python3.12 || command -v python3); echo "creating $(LLMOPS_TEST_VENV) with $$py"; \
	  "$$py" -m venv "$(LLMOPS_TEST_VENV)" && "$(LLMOPS_TEST_VENV)/bin/pip" install -q -r $(LLMOPS_DIR)/requirements-test.txt; \
	fi

llmops-test: llmops-test-venv ## Unit tests (no network, no models, no AWS); builds a light venv if needed
	"$(LLMOPS_TEST_PY)" -m pytest -q $(LLMOPS_PIPE)/tests

llmops-lint: llmops-test-venv ## ruff check of the LLMOps Python code (config: llmops/pyproject.toml)
	"$(LLMOPS_TEST_PY)" -m ruff check $(LLMOPS_DIR)

llmops-check: llmops-lint llmops-test ## Lint + tests (what CI should run)
