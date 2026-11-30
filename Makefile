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
