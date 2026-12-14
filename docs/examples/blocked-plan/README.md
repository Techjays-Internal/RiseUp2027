# Blocked plan examples

Three committed examples of a plan that Terraform accepts but infra-pilot's gates block. CI replays the
first two (`scripts/ci-policy.sh`): each blocked plan must fail Conftest with the listed rules and each
baseline must pass. The third is a real, unplanned block on a live stack, kept as evidence.

| Example | Plan source | Blocked by |
|---|---|---|
| [`aws-bedrock-wildcard/`](aws-bedrock-wildcard/README.md) | **Real AWS account**, `terraform plan` only (8 December 2026), account ID redacted | `IP-015`, `IP-016` (Conftest) |
| This folder (below) | Generated root `deployments/example-voting-app` with one regression, planned on the Floci AWS emulator (5 December 2026) | `IP-002`, `IP-003` (Conftest), gitleaks, Trivy |
| [`llm-gateway-redeploy-20261212/`](llm-gateway-redeploy-20261212/README.md) | **Real AWS account**, an actual `infra-pilot deploy` of `llm-gateway-demo` (12 December 2026, Week 3 drills) that redrafted the reviewed spec by mistake; stopped before approval, nothing applied | Checkov `CKV_AWS_260`, then `CKV_AWS_305`; AI review "do not approve" |

# Example 1: hard-coded database password

## Source

The input is a real generated root, `deployments/example-voting-app/terraform` (deployed and healthy on 4
December), copied outside the repository with one regression (`regression.diff`). All
output is real tool output, not hand-written:

- Plan: `terraform plan` (Terraform 1.17.2, AWS provider 6.75.0) against the Floci AWS emulator, local
  state, account `000000000000` (emulator). The real-AWS counterpart is `aws-bedrock-wildcard/`.
- Gates: infra-pilot's own gate code (`internal/gates.Run`) with the repository configuration
  `infra-pilot.aws.yaml`, environment `dev`, running the real TFLint, Checkov (with `policies/checkov`),
  Trivy, gitleaks and Conftest (`policies/terraform`). Run on 5 December 2026.

## What the plan tried

The regression is the mistake recorded as P34 in the lessons log: the database password is written into
the configuration instead of being read from Secrets Manager. In module `db` (ecs-service), the change:

1. moves `POSTGRES_PASSWORD` from the `secrets` map to the plain `environment` map, with a literal value;
2. drops `kms_key_arn`, so the service's logs are not encrypted with the customer-managed key.

The plan itself is valid: `Plan: 74 to add, 0 to change, 0 to destroy`. Terraform does not object.

## Which gates blocked it

Result: **blocked** (5 blocking, 27 accepted, 0 advisory). The unchanged root gives 0 blocking.

| Gate | Finding ID | Resource | Finding |
|---|---|---|---|
| Conftest | `IP-002` | `module.db.aws_ecs_task_definition.this` | `POSTGRES_PASSWORD` passed as plain environment; use secrets |
| Conftest | `IP-002` | `module.db` | Same rule at configuration level (works on first deploys when container definitions are unknown) |
| Conftest | `IP-003` | `module.db` (ecs-service) | `kms_key_arn` is not set |
| gitleaks | `hashicorp-tf-password` | `main.tf:107` | Possible secret in generated code |
| Trivy | `AWS-0036` (HIGH) | `module.db` task definition | Task definition defines sensitive environment variable(s) |

Checkov reported one extra finding, `CKV_AWS_336` (read-only root filesystem) on the `db` task
definition. It is accepted for `dev` in the risk register, so it did not block.
TFLint passed. Infracost and the application-repository scan were not configured for this run.

## How it was resolved

**Fixed, not accepted.** None of the five IDs is in the risk register, and none should be: a literal
password and a missing encryption key are not development trade-offs. Restoring the generated code
(the `secrets` map that points at `module.datastore_secrets`, plus `kms_key_arn = module.kms.key_arn`)
gives 0 blocking findings (`baseline-gates-report.json`). The same fix is what the self-remediation loop
applied on its first attempt in the 3 December test (ADR-0013). The application change for the real
deployment was to read the password from the environment (lesson P34). gitleaks was not weakened.

The 27 accepted findings are covered by risk-register entries in `infra-pilot.aws.yaml`. Each entry
has a reason, the environments it applies to, an owner and, for development exceptions, an expiry date.
The public HTTP load balancer findings (`CKV_AWS_2`, `CKV_AWS_260`, `AWS-0053`, `CKV_AWS_91`) are
accepted only for the apps named in their entry (`apps:`) and only on load balancer resources
(`resources:`), so another app's load balancer is not covered by this exception. `AWS-0104` (outbound
HTTPS) applies to `dev`/`test`.

## Files

| File | Content |
|---|---|
| `regression.diff` | The only change made to the generated root |
| `plan-excerpt.txt` | The offending task definition from `terraform plan`, plus the plan summary |
| `plan.json` / `baseline-plan.json` | `terraform show -json` of the regressed and unchanged plans |
| `gate-output.txt` | Gate summary and the raw Conftest output |
| `gates-report.json` / `baseline-gates-report.json` | Full gate reports, including accepted findings and their reasons |
| `spec-data.json` | The spec context passed to Conftest (`--data`), as the pipeline does |

CI uses these plans as a regression test: `scripts/ci-policy.sh` requires `baseline-plan.json` to pass
and `plan.json` to fail Conftest. The literal value `postgres` is a deliberate, fake example; the
repository gitleaks scan (`make lint`) does not flag these files, so no allowlist entry was needed.
