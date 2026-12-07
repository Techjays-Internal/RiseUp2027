# Single-click entry points. APP and ENV select apps/<app>/profile.yaml and envs/<app>/<env>.
.PHONY: check env plan deploy secret release

check:            ## fmt, validate, tflint, checkov
	@scripts/ci-checks.sh

env:              ## create envs/$(APP)/$(ENV) from the template
	@scripts/new-env.sh $(APP) $(ENV)

plan:             ## plan only, prints the review summary
	@scripts/plan.sh $(APP) $(ENV)

deploy:           ## plan, review, confirm, apply
	@scripts/deploy.sh $(APP) $(ENV)

secret:           ## create or update a hand-filled secret: make secret ID=bos-dev-stripe-key
	@scripts/secret.sh $(ID)

release:          ## build and roll out the app image: make release APP=bos ENV=dev SRC=../bos
	@scripts/release.sh $(APP) $(ENV) $(SRC)

# ---------------------------------------------------------------- BOS on AWS (sandbox only)
.PHONY: bos-dev bos-dev-plan bos-dev-down bos-staging bos-staging-plan bos-staging-down policy policy-self-test

bos-dev-plan:     ## plan BOS dev; writes evidence/plans/
	@scripts/aws/tf.sh plan bos dev
bos-dev:          ## single click: plan, review, approve, apply BOS dev
	@scripts/aws/tf.sh up bos dev
bos-dev-down:     ## teardown BOS dev behind the same approval
	@scripts/aws/tf.sh down bos dev

bos-staging-plan:
	@scripts/aws/tf.sh plan bos staging
bos-staging:      ## single click: plan, review, approve, apply BOS staging
	@scripts/aws/tf.sh up bos staging
bos-staging-down: ## teardown BOS staging: (1) approve turning termination protection off, (2) approve the destroy
	@TF_VAR_termination_protection=false scripts/aws/tf.sh up bos staging
	@scripts/aws/tf.sh down bos staging

policy:           ## checkov built-ins + our rules on every AWS root (offline)
	@policy/run.sh
policy-self-test: ## prove our rules catch policy/tests/bad-change
	@policy/run.sh --self-test

# ---------------------------------------------------------------- BOS the app (local mode on the hosts)
.PHONY: bos-dev-release bos-dev-tunnel bos-staging-release bos-staging-tunnel
bos-dev-release:      ## build and start BOS on the dev host (fake model, synthetic data), run preflight
	@scripts/aws/bos-release.sh dev
bos-dev-tunnel:       ## Mission Control at http://localhost:5544/mc/ through SSM
	@scripts/aws/tunnel.sh dev
bos-staging-release:
	@scripts/aws/bos-release.sh staging
bos-staging-tunnel:
	@scripts/aws/tunnel.sh staging 5545

# ---------------------------------------------------------------- demo day
.PHONY: bos-dev-check bos-staging-check
bos-dev-check:        ## sandbox account check + host online + BOS's own preflight (read-only)
	@scripts/aws/run-on-host.sh bos dev scripts/aws/checks/bos-preflight.sh
bos-staging-check:
	@scripts/aws/run-on-host.sh bos staging scripts/aws/checks/bos-preflight.sh

# ---------------------------------------------------------------- Week 2: model serving and fine-tuning
# The fine-tune runs on an Apple-silicon Mac (MLX); serving runs on bos-staging-model, next to
# BOS staging. Bring staging up first (make bos-staging). README.md, "Model serving".
.PHONY: llm-setup llm-finetune llm-test bos-staging-model bos-staging-model-plan bos-staging-model-down \
        bos-staging-model-release bos-staging-model-bench bos-staging-model-results llm-tables

llm-setup:                   ## Python env for the pipeline and the gateway (llmops/.venv)
	@cd llmops && python3.12 -m venv .venv && .venv/bin/pip -q install -r requirements.txt

llm-finetune:                ## download -> check and clean data -> LoRA train -> merge, GGUF, version (about 40 min on an M5)
	@cd llmops && .venv/bin/python finetune/download.py && .venv/bin/python finetune/prepare.py \
	  && .venv/bin/python finetune/train.py && .venv/bin/python finetune/export.py

llm-test:                    ## gateway tests (no model, no network) + rebuild the result tables
	@cd llmops/gateway && ../.venv/bin/python -m pytest -q test_gateway.py
	@cd llmops && .venv/bin/python bench/tables.py --check

bos-staging-model-plan:      ## plan model serving; writes evidence/plans/
	@scripts/aws/tf.sh plan bos staging-model
bos-staging-model:           ## single click: plan, review, approve, apply model serving
	@scripts/aws/tf.sh up bos staging-model
bos-staging-model-down:      ## teardown model serving behind the same approval (BOS staging stays)
	@scripts/aws/tf.sh down bos staging-model
bos-staging-model-release:   ## upload the versioned models + gateway, start them, smoke test
	@scripts/aws/model-release.sh
bos-staging-model-bench:     ## quality on every held-out row + load at concurrency 1/4/8, on the host
	@scripts/aws/model-bench.sh
llm-tables:                  ## raw results -> llmops/results/RESULTS.md
	@cd llmops && .venv/bin/python bench/tables.py
bos-staging-model-dashboard: ## save the dashboard graphs as PNGs into llmops/results/dashboard/
	@scripts/aws/dashboard-snapshot.sh
bos-staging-model-brain-check: ## the Brain's own SDK calls the gateway from the BOS staging host (log in evidence/deploys/)
	@. ./config.aws.env && export AWS_PROFILE AWS_REGION && \
	  gw=$$(cd envs/bos/staging-model && terraform output -raw gateway_url) && \
	  scripts/aws/run-on-host.sh bos staging scripts/aws/checks/brain-to-gateway.sh "$$gw" \
	  | tee evidence/deploys/brain-to-gateway-$$(date -u +%Y%m%dT%H%M%SZ).log
