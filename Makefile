VERSION ?= 0.1.0
export TF_PLUGIN_CACHE_DIR ?= $(HOME)/.cache/infra-pilot/terraform-plugins
BIN     := bin/infra-pilot

AWS_ENV := AWS_ENDPOINT_URL=http://localhost:4566 AWS_ACCESS_KEY_ID=test AWS_SECRET_ACCESS_KEY=test AWS_DEFAULT_REGION=us-east-1
GCP_ENV := GOOGLE_OAUTH_ACCESS_TOKEN=fake GOOGLE_PROJECT=infra-pilot-local GOOGLE_REGION=us-central1

# Modules that have tests/ (one terraform test run per module, against the local emulators).
AWS_MODULES := $(patsubst %/tests,%,$(wildcard modules/aws/*/tests))
GCP_MODULES := $(patsubst %/tests,%,$(wildcard modules/gcp/*/tests))

.PHONY: install build test lint golden scan-bench up down policy-test module-test module-test-aws module-test-gcp module-validate ci ci-validate ci-policy grade eval eval-reliability eval-sanity eval-check eval-triage demo security

build: ## Build the CLI
	go build -ldflags "-X main.version=$(VERSION)" -o $(BIN) ./cmd/infra-pilot

test: ## Run unit tests
	go test ./...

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

ci-validate: ## CI: terraform fmt -check, then init -backend=false + validate on every module, example and deployment root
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
	go run ./cmd/infra-pilot eval --suite triage --out evals/results/triage-loop
	go run ./cmd/infra-pilot eval --suite triage --investigate-steps 0 --out evals/results/triage-noloop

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
