# Lambda function (`aws/lambda-function`)

Lambda function from a zip archive or a container image, with its execution role, log group and optional dead-letter queue and VPC attachment.

## Usage

```hcl
module "fn" {
  source           = "../../modules/aws/lambda-function"
  name             = "orders"
  filename         = "build/orders.zip"
  source_code_hash = filebase64sha256("build/orders.zip")
  runtime          = "python3.13"
  handler          = "app.handler"
  kms_key_arn      = module.kms.key_arn
}
```

## Security defaults

- Execution role is least-privilege: logs to its own log group only, plus the DLQ and KMS key when set.
- Environment variables encrypted with the customer-managed key (non-secret values only; secrets are read from Secrets Manager at runtime).
- X-Ray active tracing.
- Log group with retention and the customer-managed key.
- Optional reserved concurrency, dead-letter target, VPC attachment and code signing (`code_signing_config_arn`).

## Local emulator (Floci)

**Runs for real**: the function executes in a container (zip and image packages). Verified by `terraform test`, and invoked end to end through API Gateway in `_examples/compute-lambda`.

## Scanner notes

Checkov CKV_AWS_272 (code signing) fires unless `code_signing_config_arn` is set; set it in production with an AWS Signer profile.

## Inputs

| Name | Type | Default | Description |
|---|---|---|---|
| `name` | `string` | required | Function name. |
| `filename` | `string` | `null` | Path to the zip package (Zip functions). Set exactly one of filename or image_uri. |
| `source_code_hash` | `string` | `null` | Base64 SHA-256 of the zip package, so code changes trigger an update. |
| `image_uri` | `string` | `null` | Container image URI (Image functions). Set exactly one of filename or image_uri. |
| `runtime` | `string` | `"python3.13"` | Runtime for Zip functions, e.g. python3.13 or nodejs22.x. |
| `handler` | `string` | `"app.handler"` | Handler for Zip functions, e.g. app.handler. |
| `memory_size` | `number` | `256` | Memory in MB. |
| `timeout` | `number` | `30` | Timeout in seconds. |
| `reserved_concurrent_executions` | `number` | `10` | Maximum concurrent executions (protects downstream systems and cost). -1 means unreserved. |
| `environment` | `map(string)` | `{}` | Plain, NON-SECRET environment variables (encrypted at rest with kms_key_arn). Read secrets from Secrets Manager at runtime instead. |
| `dead_letter_target_arn` | `string` | `null` | SQS queue (or SNS topic) ARN for failed asynchronous invocations. |
| `subnet_ids` | `list(string)` | `[]` | Private subnets to run the function in a VPC (needed to reach private resources). Empty = no VPC. |
| `security_group_ids` | `list(string)` | `[]` | Security groups when running in a VPC. |
| `additional_policy_statements` | `list(any)` | `[]` | Extra least-privilege IAM statements the function needs (e.g. read one DynamoDB table). |
| `log_retention_days` | `number` | `365` | Log retention in days. |
| `kms_key_arn` | `string` | `null` | Customer-managed KMS key for environment variables and logs (module kms-key output key_arn). |
| `tags` | `map(string)` | `{}` | Tags applied to every resource. |
| `code_signing_config_arn` | `string` | `null` | Lambda code signing configuration (AWS Signer) that only allows trusted, signed packages. Recommended in production. |

## Outputs

| Name | Description |
|---|---|
| `function_name` | Function name (health check: aws lambda invoke --function-name). |
| `function_arn` | Function ARN. |
| `invoke_arn` | Invoke ARN, for API Gateway integrations. |
| `role_name` | Execution role name, to attach further least-privilege policies. |
| `log_group` | CloudWatch log group of the function. |

## Tests

`terraform test` in this directory runs against the local emulator (`AWS_ENDPOINT_URL=http://localhost:4566`), applies the module, checks its outputs and destroys everything.
