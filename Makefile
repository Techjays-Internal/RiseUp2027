# devops-infra-bos-deploy: every entry point. Read README.md first. Run from Git Bash (Windows) or any bash.
#
# No AWS credentials needed (what an evaluator runs):
#   make validate         all checks: fmt, guard, checkov, policy self-test, validate, terraform test, offline plans
#   make validate-quick   the fast subset (no terraform init)
#   make policy-check     prove the policies catch insecure changes (negative tests)
#   make offline-plan-<env>                      a real plan with fake credentials -> evidence/plans/<env>/
#   make cost-<env>                              cost estimate of the committed offline plan
#
# Your sandbox (scripts/preflight.sh checks the account and region before anything touches AWS):
#   make whoami                          who am I (masked); is it the sandbox?   <env> = any folder in envs/ (make envs)
#   make up-<env>                        ONE command: deploy-<env>, then app-deploy-<env> (two typed approvals)
#   make down-<env>                      tear the environment down (= destroy-<env>; images and bundles go with it)
#   make plan-<env>                      plan + gates + review + cost estimate (changes nothing)
#   make deploy-<env>                    plan ... -> YOU type the approval -> apply exactly that plan -> smoke check
#   make destroy-<env>                   destroy plan ... -> YOU type the approval -> apply
#   make app-preflight-<env>             is the host ready for BOS? (read-only, over SSM)
#   make app-status-<env>                which BOS release runs and the services' state (read-only)
#   make app-deploy-<env>                package the BOS source, YOU approve, CodeBuild -> ECR, the host pulls, BOS starts
#   make app-deploy-<env> RELEASE=r-...  redeploy / roll back to an earlier release (images already in ECR)
#   make release                         package the BOS source snapshots only (no AWS; .release/<id>/)
#   make stop-dev / start-dev            stop the instance between sessions (disks and IP still cost)
#   make output-dev                      the environment's outputs
#   make bootstrap-plan / bootstrap-apply / bootstrap-output   one-time state bucket (+ optional GitHub OIDC)

SHELL := bash
# Every envs/<name>/ with a terraform.tfvars gets the full set of targets (D56).
ENVS := $(sort $(notdir $(patsubst %/,%,$(dir $(wildcard envs/*/terraform.tfvars)))))
PYTHON ?= python
RELEASE ?=

.PHONY: help envs release validate validate-quick policy-check whoami bootstrap-plan bootstrap-apply bootstrap-output

help:
	@sed -n '2,23p' Makefile | sed 's/^# \{0,1\}//'

envs:
	@echo $(ENVS)

validate:
	bash scripts/check.sh

validate-quick:
	bash scripts/check.sh quick

policy-check:
	bash policies/tests/run.sh

whoami:
	bash scripts/preflight.sh dev

bootstrap-plan:
	bash scripts/bootstrap.sh plan

bootstrap-apply:
	bash scripts/bootstrap.sh apply

bootstrap-output:
	bash scripts/bootstrap.sh output

release:
	$(PYTHON) scripts/release.py

# One explicit, phony target per environment and action. (Pattern rules such as "deploy-%:" are skipped by GNU make
# for .PHONY targets, so "make deploy-dev" would silently do nothing; found by `make -n`, 3 Dec 2026.)
define ENV_TARGETS
.PHONY: up-$(1) down-$(1) plan-$(1) deploy-$(1) destroy-$(1) output-$(1) offline-plan-$(1) cost-$(1) app-preflight-$(1) app-status-$(1) app-deploy-$(1) stop-$(1) start-$(1)
up-$(1):
	bash scripts/deploy.sh $(1) deploy
	bash scripts/app.sh $(1) deploy
down-$(1):
	bash scripts/deploy.sh $(1) destroy
plan-$(1):
	bash scripts/deploy.sh $(1) plan
deploy-$(1):
	bash scripts/deploy.sh $(1) deploy
destroy-$(1):
	bash scripts/deploy.sh $(1) destroy
output-$(1):
	bash scripts/deploy.sh $(1) output
offline-plan-$(1):
	bash scripts/offline-plan.sh $(1)
cost-$(1):
	$(PYTHON) scripts/cost_estimate.py evidence/plans/$(1)/plan.json
app-preflight-$(1):
	bash scripts/app.sh $(1) preflight
app-status-$(1):
	bash scripts/app.sh $(1) status
app-deploy-$(1):
	bash scripts/app.sh $(1) deploy $(RELEASE)
stop-$(1):
	bash scripts/instance.sh $(1) stop
start-$(1):
	bash scripts/instance.sh $(1) start
endef
$(foreach e,$(ENVS),$(eval $(call ENV_TARGETS,$(e))))
