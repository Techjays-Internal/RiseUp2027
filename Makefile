# Week 2 entry points. Offline targets need nothing; the rest need config.env and the sandbox profile.
SHELL := bash
PY ?= python
.PHONY: help check data report quota bootstrap-plan plan destroy-plan apply secrets start stop status \
        sync serve serve-down keys brain-check smoke-train train eval-base eval-ft eval-gemini eval-all load tunnel-grafana tunnel-gateway

help:            ## list targets
	@grep -E '^[a-z-]+:.*##' Makefile | sed 's/:.*##/\t/'

# ---- offline (fresh clone, no cloud, no GPU)
check:           ## fmt + validate Terraform, unit tests, compose config, checkov if installed
	@bash scripts/check.sh
data:            ## download banking77 at the pinned commit, run the data checks, write the splits
	@$(PY) pipeline/data_prep.py --out data
report:          ## results/raw -> results/summary.csv + results/TABLES.md
	@$(PY) pipeline/report.py

# ---- infrastructure (plan -> person reads it -> apply that exact plan)
quota:           ## can the sandbox run a g5.xlarge?
	@bash scripts/quota.sh
bootstrap-plan:  ## one time: state + artifacts buckets
	@bash scripts/tf.sh plan bootstrap
plan:            ## plan the GPU host
	@bash scripts/tf.sh plan gpu
destroy-plan:    ## plan the teardown of the GPU host (buckets stay)
	@bash scripts/tf.sh destroy gpu
apply:           ## make apply STACK=gpu PLAN=<id> APPROVED_BY=<name>
	@APPROVED_BY=$(APPROVED_BY) bash scripts/tf.sh apply $(STACK) $(PLAN)
secrets:         ## .env -> SSM SecureString (/bos-llm/GEMINI_API_KEY, HF_TOKEN)
	@bash scripts/secrets.sh
start stop status: ## GPU host power (stopped = no GPU charge)
	@bash scripts/host.sh $@

# ---- on the GPU host, through SSM
serve:           ## start vLLM + gateway + Prometheus + Grafana, wait for health
	@bash scripts/remote.sh "serving/up.sh" 2400
serve-down:
	@bash scripts/remote.sh "serving/down.sh"
keys:            ## issue the bench and brain gateway keys (rate-limited, budgeted)
	@bash scripts/remote.sh "serving/make-keys.sh"
smoke-train:     ## 20-step training run to prove the pipeline end to end
	@bash scripts/remote.sh "pipeline/train.sh --max-steps 20" 3600
train:           ## full QLoRA run (about an hour), then serve the adapter as model "ft"
	@bash scripts/remote.sh "pipeline/train.sh" 14400
eval-base eval-ft eval-gemini: ## quality on the full held-out set through the gateway
	@bash scripts/remote.sh "python3 pipeline/evaluate.py --model $(subst eval-,,$@)" 7200
eval-all: eval-base eval-ft eval-gemini
load:            ## make load MODEL=ft C=16 N=800
	@bash scripts/remote.sh "python3 pipeline/evaluate.py --model $(MODEL) --concurrency $(C) --limit $(N) --tag load" 7200
brain-check:     ## the Brain's key: Gemini-format call, allowlist on both routes, rate limit
	@bash scripts/remote.sh "serving/brain-check.sh"
tunnel-grafana:  ## http://localhost:3000
	@bash scripts/tunnel.sh 3000
tunnel-gateway:  ## http://localhost:4000
	@bash scripts/tunnel.sh 4000

# ---- local, no GPU: the gateway with the hosted model only (used while the GPU quota was in review)
.PHONY: local-up local-keys local-check local-eval-gemini local-load-gemini local-down
local-up:          ## gateway + Postgres + Prometheus + Grafana on this laptop (needs Docker, .env)
	@bash serving/local.sh up
local-keys:
	@bash serving/local.sh keys
local-check:       ## brain-check against the local gateway: Gemini route, allowlist, rate limit
	@WHERE=local KEY_FILE=serving/.local-state/key-brain ALLOWED=gemini DENIED=base CALLS=15 RPM=10 bash serving/brain-check.sh
local-eval-gemini: ## Gemini on the full held-out set through the local gateway
	@GATEWAY_KEY=$$(cat serving/.local-state/key-bench) $(PY) pipeline/evaluate.py --model gemini
local-load-gemini: ## make local-load-gemini C=8 N=400
	@GATEWAY_KEY=$$(cat serving/.local-state/key-bench) $(PY) pipeline/evaluate.py --model gemini --concurrency $(C) --limit $(N) --tag load
local-down:
	@bash serving/local.sh down
