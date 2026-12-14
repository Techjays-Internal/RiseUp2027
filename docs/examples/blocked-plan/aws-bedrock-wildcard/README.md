# Blocked plan example (real AWS): wildcard Bedrock permissions

## Source

A `terraform plan` against the **real AWS account** (us-east-1, profile `infra-pilot`), run on
8 December 2026 with Terraform 1.17.2 and AWS provider 6.75.0. Plan only: nothing was applied, and the
plan used local state. The account ID and the caller identity are redacted (`<account-id>`,
`<operator>`) in every committed file. Each plan took about 4 seconds.

```sh
cd docs/examples/blocked-plan/aws-bedrock-wildcard
AWS_PROFILE=infra-pilot terraform init
AWS_PROFILE=infra-pilot terraform plan -out=blocked.tfplan                         # regression (default)
AWS_PROFILE=infra-pilot terraform plan -var regression=false -out=baseline.tfplan  # baseline
terraform show -json blocked.tfplan > plan.json      # then redact the account ID
conftest test --policy ../../../../policies/terraform --data spec-data.json --namespace infrapilot plan.json
```

The root (`main.tf`, `providers.tf`) uses the library modules `kms-key`, `vpc-network`, `ecs-cluster`
and `ecs-service`, as a generated root does, for a gateway service that calls Amazon Bedrock.

## What the plan tried

The gateway's task role may call **any** Bedrock model, in two ways:

1. **Module input.** The `ecs-service` statement in `task_policy_statements` names a wildcard model
   ARN, `arn:aws:bedrock:*::foundation-model/*`. The module's own validation rejects `"*"`,
   `service:*`, `NotAction` and `iam:PassRole`, but a wildcard *inside* an ARN passes it.
   (A first attempt with `Resource = "*"` was stopped by that validation before any plan existed.)
2. **Tier 3 raw resource.** `aws_iam_role_policy.custom_bedrock_all` grants `bedrock:*` on `"*"` to the
   same role. Raw resources do not pass through module validation at all.

Terraform does not object: `Plan: 22 to add, 0 to change, 0 to destroy` (`plan-excerpt.txt`).

## Which gate blocked it

Conftest (`policies/terraform`), 5 failures (`conftest-output.txt`):

| Rule | Resource | Finding |
|---|---|---|
| `IP-015` | `aws_iam_role_policy.custom_bedrock_all[0]` | wildcard action `bedrock:*` |
| `IP-015` | `aws_iam_role_policy.custom_bedrock_all[0]` | `bedrock:*` granted on `Resource "*"` |
| `IP-016` | `aws_iam_role_policy.custom_bedrock_all[0]` | Bedrock access on `"*"` |
| `IP-016` | `module.gateway.aws_iam_role_policy.task[0]` | `bedrock:InvokeModel` on `foundation-model/*` |
| `IP-016` | `module.gateway.aws_iam_role_policy.task[0]` | `bedrock:InvokeModelWithResponseStream` on `foundation-model/*` |

`IP-009` (warning) flags the Tier 3 raw resource for extra review. None of these IDs can be accepted in
the risk register for this case: over-broad model access is not a development trade-off.

## How it is resolved

The baseline (`-var regression=false`) gives the role exactly the three models the gateway uses, the same
statement as `deployments/llm-gateway-demo`:

```hcl
Action   = ["bedrock:InvokeModel", "bedrock:InvokeModelWithResponseStream"]
Resource = [
  "arn:aws:bedrock:us-east-1::foundation-model/amazon.nova-micro-v1:0",
  "arn:aws:bedrock:us-east-1::foundation-model/amazon.nova-pro-v1:0",
  "arn:aws:bedrock:us-east-1::foundation-model/qwen.qwen3-32b-v1:0",
]
```

Conftest then reports 0 failures (`baseline-conftest-output.txt`; the `IP-009` warning remains because
the raw resource block is still in the configuration with `count = 0`).

## Files

| File | Content |
|---|---|
| `main.tf`, `providers.tf`, `.terraform.lock.hcl` | The root (variable `regression` switches between the two plans) |
| `plan.json` / `baseline-plan.json` | `terraform show -json` of the regression and baseline plans (redacted) |
| `plan-excerpt.txt` | The two offending IAM policies from `terraform plan`, plus the plan summary |
| `conftest-output.txt` / `baseline-conftest-output.txt` | Raw Conftest output |
| `spec-data.json` | Spec context passed to Conftest (`--data`); the gateway has no public service here |
