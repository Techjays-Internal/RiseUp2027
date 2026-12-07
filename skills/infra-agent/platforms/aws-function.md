# Platform: functions on Lambda + API Gateway

## Use this when (evidence)
- The repository is already function-shaped: `serverless.yml` (`functions:` with `httpApi`
  events), a SAM `template.yaml`, handlers such as `handler.create` with no long-running server,
  or queue and schedule triggers.
- Example in this repository: `deployments/aws-python-http-api-with-dynamodb/` (five HTTP
  functions from `serverless.yml`; routes inferred from handler names and flagged as an assumption).

Not this platform: an HTTP server that listens on a port (Express, Django, Gin). That is a
container (`aws-managed-web.md` or `aws-ecs.md`); `internal/target` moves such apps off `function`.

## Modules
| Need | Module |
|---|---|
| Each function | `lambda-function` (`filename`/`source_code_hash` from `var.function_packages`, `runtime`, `handler`, `log_retention_days`, `kms_key_arn`, `dead_letter_target_arn`, `code_signing_config_arn`) |
| HTTP entry | one `apigateway-http-api` (`routes`, `route_functions`, throttling) |
| Data | `dynamodb-table`, `sqs-queue`, `sns-topic`, `s3-bucket` as the spec declares |
| Permissions | `additional_policy_statements` naming exact resource ARNs (Conftest IP-015) |

## dev vs staging
| Setting | dev | staging | Why |
|---|---|---|---|
| Reserved concurrency | none | set to protect downstream stores | cost and blast radius |
| API throttling | module default | explicit burst and rate | abuse protection |
| Code signing | dev accepted risk | required (the dev-only entry does not apply) | register entries are environment-scoped |
| Logs | module default | at least 365 days | ENV-006 |
| Runtime | as the repo states, if Lambda supports it | same | the spec note says to check support |

Replica, NAT, ALB and autoscaling rules do not apply to functions (`ApplyProfile` skips them).

## Health check
An HTTP route of the API returns a non-5xx response (infra-pilot checks the `endpoints`
output). Queue and schedule functions: check the last invocation and its errors after a test event.

## Teardown caveats
DynamoDB tables and buckets are deleted with the stack, data included: say so when data must be
kept. Log groups that Lambda created outside Terraform can remain; list them.
