# API Gateway HTTP API (`aws/apigateway-http-api`)

HTTP API (API Gateway v2) that proxies routes to a Lambda function, with a `$default` auto-deployed stage, throttling and access logs.

## Usage

```hcl
module "api" {
  source               = "../../modules/aws/apigateway-http-api"
  name                 = "orders"
  lambda_invoke_arn    = module.fn.invoke_arn
  lambda_function_name = module.fn.function_name
  routes               = ["GET /orders", "POST /orders"]
  kms_key_arn          = module.kms.key_arn
}
```

## Security defaults

- Routes require IAM-signed requests (`AWS_IAM`) by default; `NONE` must be chosen explicitly for a public API.
- Stage-level throttling (burst and rate limits).
- Access logs in a CloudWatch log group with retention and the customer-managed key.
- Lambda permission scoped to this API's execution ARN.

## Local emulator (Floci)

**Runs for real.** Requests are routed to the Lambda container. Locally the API is reached at `http://localhost:4566/execute-api/<api_id>/$default/<path>`; `api_endpoint` is the AWS hostname. `_examples/compute-lambda` calls the API end to end.

## Scanner notes

Checkov and Trivy: no findings.

## Inputs

| Name | Type | Default | Description |
|---|---|---|---|
| `name` | `string` | required | API name. |
| `lambda_invoke_arn` | `string` | required | Invoke ARN of the backing function (module lambda-function output invoke_arn). |
| `lambda_function_name` | `string` | required | Name of the backing function (module lambda-function output function_name). |
| `routes` | `list(string)` | `["ANY /{proxy+}"]` | Route keys sent to the function, e.g. ["GET /", "ANY /{proxy+}"]. |
| `authorization_type` | `string` | `"AWS_IAM"` | Route authorization: AWS_IAM (default, signed requests only), JWT, CUSTOM, or NONE for a deliberately public API. |
| `throttling_burst_limit` | `number` | `100` | Default route burst limit. |
| `throttling_rate_limit` | `number` | `50` | Default route steady-state requests per second. |
| `integration_timeout_ms` | `number` | `29000` | Integration timeout in milliseconds (max 30000). |
| `log_retention_days` | `number` | `365` | Access log retention in days. |
| `kms_key_arn` | `string` | `null` | Customer-managed KMS key for access logs (module kms-key output key_arn). |
| `tags` | `map(string)` | `{}` | Tags applied to every resource. |

## Outputs

| Name | Description |
|---|---|
| `api_endpoint` | Base URL of the API (health check: GET <api_endpoint>/<path>). |
| `api_id` | API identifier. |
| `execution_arn` | Execution ARN, for IAM policies and permissions. |

## Tests

`terraform test` in this directory runs against the local emulator (`AWS_ENDPOINT_URL=http://localhost:4566`), applies the module, checks its outputs and destroys everything.
