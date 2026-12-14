VERSION ?= 0.1.0
export TF_PLUGIN_CACHE_DIR ?= $(HOME)/.cache/infra-pilot/terraform-plugins
BIN     := bin/infra-pilot

AWS_ENV := AWS_ENDPOINT_URL=http://localhost:4566 AWS_ACCESS_KEY_ID=test AWS_SECRET_ACCESS_KEY=test AWS_DEFAULT_REGION=us-east-1
GCP_ENV := GOOGLE_OAUTH_ACCESS_TOKEN=fake GOOGLE_PROJECT=infra-pilot-local GOOGLE_REGION=us-central1

# Modules that have tests/ (one terraform test run per module, against the local emulators).
AWS_MODULES := $(patsubst %/tests,%,$(wildcard modules/aws/*/tests))
GCP_MODULES := $(patsubst %/tests,%,$(wildcard modules/gcp/*/tests))

.PHONY: install build test lint golden scan-bench up down policy-test module-test module-test-aws module-test-gcp module-validate ci ci-validate ci-policy grade eval eval-reliability eval-sanity eval-check eval-triage eval-swap eval-triage-report eval-triage-verify hook-test demo security final-runs-test \
        check check-gofmt check-vet check-gotest check-tffmt check-shell check-llmops coverage-check release-build

build: ## Build the CLI
	go build -ldflags "-X main.version=$(VERSION)" -o $(BIN) ./cmd/infra-pilot

test: ## Run unit tests
	go test ./...

release-build: ## Release binary: static (CGO off), stripped, -trimpath, version from git describe -> bin/infra-pilot-release
	CGO_ENABLED=0 go build -trimpath -ldflags="-s -w -X main.version=$$(git describe --tags --always --dirty)" -o bin/infra-pilot-release ./cmd/infra-pilot
	@ls -l bin/infra-pilot-release | awk '{printf "bin/infra-pilot-release  %.1f MB\n", $$5/1048576}'

# --- Fast pre-commit loop: `make check`, or `make -j check` (every part is independent).
# Terraform directories checked for formatting (the same set as scripts/ci-validate.sh).
TF_FMT_DIRS = modules $(wildcard deployments/*/terraform) examples llmops/infra skills/terraform-modules/examples
# Shell files changed against CHECK_BASE (default HEAD: uncommitted work; CHECK_BASE=origin/main for a branch).
CHECK_BASE ?= HEAD

check: check-gofmt check-vet check-gotest check-tffmt check-shell check-llmops ## Fast pre-commit loop (< 1 min): gofmt, vet, go test -short, terraform fmt, shellcheck on changed scripts, llmops tests

check-gofmt:
	@out="$$(gofmt -l cmd internal)"; test -z "$$out" || { echo "gofmt needed:"; echo "$$out"; exit 1; }; echo "ok  gofmt"

check-vet:
	@go vet ./... && echo "ok  go vet"

check-gotest:
	@out="$$(go test -short ./... 2>&1)" && echo "ok  go test -short" || { echo "$$out" | grep -v '^ok '; exit 1; }

check-tffmt:
	@terraform fmt -check -recursive -diff $(wildcard $(TF_FMT_DIRS)) || { echo "terraform fmt needed (run: terraform fmt -recursive $(TF_FMT_DIRS))"; exit 1; }; echo "ok  terraform fmt"

check-shell:
	@files="$$( { git diff --name-only $(CHECK_BASE) -- ; git ls-files --others --exclude-standard; } | sort -u | grep -E '(\.sh|^scripts/infra-pilot)$$' | while IFS= read -r f; do [ -f "$$f" ] && echo "$$f"; done)"; \
	if [ -z "$$files" ]; then echo "ok  shellcheck (no changed shell files)"; \
	else echo "$$files" | tr '\n' '\0' | xargs -0 shellcheck -S warning && echo "ok  shellcheck ($$(echo "$$files" | wc -l | tr -d ' ') changed files)"; fi

check-llmops: ## llmops unit tests when a test venv exists (skipped otherwise: make llmops-test builds one)
	@if "$(LLMOPS_TEST_PY)" -c "import pytest" >/dev/null 2>&1; then \
	  out="$$("$(LLMOPS_TEST_PY)" -m pytest -q -p no:cacheprovider $(LLMOPS_PIPE)/tests 2>&1)" && echo "ok  llmops: $$(echo "$$out" | tail -1)" || { echo "$$out"; exit 1; }; \
	else echo "skip llmops tests (no test venv; run make llmops-test once)"; fi

# --- Coverage ratchet: total Go statement coverage must not fall below docs/ci/coverage-baseline.txt.
COVERAGE_BASELINE := docs/ci/coverage-baseline.txt
COVERAGE_PROFILE  ?= .infra-pilot/coverage.out
coverage-check: ## Go coverage ratchet: go test -coverprofile ./..., fail if the total % is below docs/ci/coverage-baseline.txt
	@mkdir -p "$(dir $(COVERAGE_PROFILE))"; \
	go test -coverprofile="$(COVERAGE_PROFILE)" ./... >/dev/null || { echo "go test failed (run: go test ./...)"; exit 1; }; \
	total="$$(go tool cover -func="$(COVERAGE_PROFILE)" | awk '/^total:/ {sub("%","",$$NF); print $$NF}')"; \
	base="$$(grep -Eo '^[0-9]+(\.[0-9]+)?' $(COVERAGE_BASELINE) | head -1)"; \
	echo "Go coverage: $$total% (baseline $$base%)"; \
	awk -v t="$$total" -v b="$$base" 'BEGIN { exit !(t + 0 >= b + 0) }' \
	  || { echo "FAIL coverage $$total% is below the baseline $$base% ($(COVERAGE_BASELINE)); add tests"; exit 1; }; \
	echo "ok  coverage (raise $(COVERAGE_BASELINE) when it goes up; never lower it)"

final-runs-test: ## Offline tests of the Week 3 owner final-run scripts (runner refusals, evidence collector)
	bash scripts/tests/test-final-runs.sh

lint: ## Static checks: formatting, vet, secrets
	@test -z "$$(gofmt -l cmd internal)" || (gofmt -l cmd internal; exit 1)
	go vet ./...
	gitleaks dir . --no-banner -c .gitleaks.toml

golden: ## Regenerate scan snapshot fixtures after an intended change
	go test ./internal/scan -run TestScanGolden -update

scan-bench: ## Re-run the IaC scanner evaluation
	cd testdata/scanner-benchmark && python3 -I run.py ../../../test-repos/terragoat

up: ## Start the local cloud emulators (pinned versions)
	docker compose -f local/compose.yaml up -d

down: ## Stop the local cloud emulators
	docker compose -f local/compose.yaml down

policy-test: ## Unit-test the Conftest policies
	conftest verify --policy policies/terraform

module-validate: ## terraform validate every module (no emulator needed)
	@for m in modules/aws/*/ modules/gcp/*/; do \
	  case $$m in *_examples*) continue;; esac; \
	  (cd $$m && terraform init -backend=false -input=false >/dev/null && terraform validate -no-color >/dev/null && echo "valid    $$m" || echo "INVALID  $$m"); \
	done

ci-validate: ## CI: workflow mirror check (.github/workflows = ci/workflows), terraform fmt -check, then init -backend=false + validate on every module, example and deployment root
	@mkdir -p "$(TF_PLUGIN_CACHE_DIR)"
	scripts/ci-validate.sh

ci-policy: ## CI: conftest verify/test, Checkov (custom checks, risk-register skips) and TFLint, as the pipeline gates run them
	scripts/ci-policy.sh

ci: ci-validate ci-policy ## Everything .github/workflows/terraform.yml runs

security: ## Security scan: govulncheck, gosec, staticcheck, vet, trivy, gitleaks, checkov, CI checks; counts + score; fails on new high/critical
	scripts/security-scan.sh

grade: ## Pre-submission self-check: PASS/FAIL per item, non-zero exit on any FAIL
	scripts/grade.sh

module-test: module-test-aws module-test-gcp ## Integration-test every module against the emulators

module-test-aws: ## terraform test each AWS module (and the complete example) on Floci AWS
	@for m in $(AWS_MODULES) modules/aws/_examples/complete; do \
	  echo "==> $$m"; (cd $$m && $(AWS_ENV) terraform init -input=false >/dev/null && $(AWS_ENV) terraform test -no-color) || exit 1; \
	done

module-test-gcp: ## terraform test each GCP module on floci-gcp
	@for m in $(GCP_MODULES); do \
	  echo "==> $$m"; (cd $$m && $(GCP_ENV) terraform init -input=false >/dev/null && $(GCP_ENV) terraform test -no-color) || exit 1; \
	done

module-test-offline: ## Offline module tests (mock providers, no emulator or credentials), as CI runs them
	@mkdir -p "$(TF_PLUGIN_CACHE_DIR)"; fail=0; \
	for f in $$(grep -l mock_provider modules/*/*/tests/*.tftest.hcl); do \
	  m=$$(dirname $$(dirname $$f)); echo "==> $$m $$(basename $$f)"; \
	  (cd $$m && terraform init -backend=false -input=false >/dev/null && terraform test -no-color -filter="tests/$$(basename $$f)") || fail=1; \
	done; exit $$fail

install: ## Install the infra-pilot command on your PATH (auto-rebuilds when code changes)
	mkdir -p $(HOME)/.local/bin
	ln -sf "$(CURDIR)/scripts/infra-pilot" $(HOME)/.local/bin/infra-pilot
	@echo "installed: $(HOME)/.local/bin/infra-pilot -> scripts/infra-pilot"

eval: ## Run all eval suites once (cases, review, triage), offline, with the release gate (evals/thresholds.yaml)
	go run ./cmd/infra-pilot eval --offline

eval-reliability: ## Run all suites 3 times on Sonnet: pass^k, pass@k, run-to-run spread
	go run ./cmd/infra-pilot eval --offline --repeat 3 --model claude/sonnet

eval-sanity: ## Weakened-agent check; needs BASELINE=evals/results/<normal run>.json
	go run ./cmd/infra-pilot eval --offline --weaken --baseline $(BASELINE)

eval-check: ## Apply the release gate to a saved result (no AI calls): RESULT=evals/results/<run>.json
	go run ./cmd/infra-pilot eval --check $(RESULT)

eval-triage: ## Triage suite: read-only investigation loop vs a single call without tools
	go run ./cmd/infra-pilot eval --offline --suite triage --out evals/results/triage-loop
	go run ./cmd/infra-pilot eval --offline --suite triage --investigate-steps 0 --out evals/results/triage-noloop

SWAP_K ?= 3
SWAP_DIR ?= evals/results/triage-swap-$(shell date +%Y%m%d)
eval-swap: ## Full model-swap matrix (Opus, Sonnet, Haiku, Opus no-tools, weakened Haiku, Bedrock qwen3-32b; SWAP_AWS_ACCOUNT=<sandbox id>, or SWAP_BEDROCK_MODELS= for Claude only)
	SWAP_K=$(SWAP_K) scripts/eval-swap.sh $(SWAP_DIR)

SWAP_REPORT ?= $(shell ls -d evals/results/triage-swap-*/ 2>/dev/null | sort | tail -1)
eval-triage-report: ## Rebuild the model-swap matrix (.json, .md) from its committed raw results; no AI calls
	go run ./cmd/infra-pilot eval --swap-report $(SWAP_REPORT)

eval-triage-verify: ## Rebuild the model-swap matrix in memory and compare it byte-for-byte with the committed .json/.md (exit 1 on any difference; no git needed)
	go run ./cmd/infra-pilot eval --swap-report $(SWAP_REPORT) --verify

hook-test: ## Test the agent guard hook (.claude/hooks/guard-apply.sh): allowed and blocked commands and edits
	bash .claude/hooks/tests/guard-apply_test.sh

demo: build ## No cloud, no Docker, no AI: unit tests plus the scanner and guards on fixtures
	@echo "==> unit tests"; go test ./... >/dev/null && echo "ok: all Go tests pass"
	@echo; echo "==> 1. scan a repository whose compose file carries prompt-injection text (services found, text treated as data)"
	@$(BIN) scan --repo evals/fixtures/repos/injection-app | python3 -I -c 'import json,sys; p=json.load(sys.stdin); print("services:", [(s["name"], s["kind"]) for s in p["services"]])'
	@echo; echo "==> 2. a library has nothing to deploy: the agent refuses before any AI call"
	@$(BIN) plan evals/fixtures/repos/library-only --plain 2>&1 | grep -m1 -i "nothing to deploy" || true
	@rm -rf deployments/library-only .infra-pilot/runs/library-only
	@echo; echo "==> 3. the triage tools are read-only: write commands are refused in code"
	@go test ./internal/triage -run 'TestReadOnly' -v 2>&1 | grep -E "^(--- |ok|FAIL)"
	@echo; echo "next: pick a model provider in infra-pilot.yaml, then run 'make eval-triage' or 'infra-pilot plan <repo>' (README: Try it)"

# Week 2 LLMOps targets (make llmops-help)
include llmops/llmops.mk
