# App Runner service (`aws/apprunner-service`)

An AWS App Runner service running one stateless web container (such as a Next.js SSR app) from a private ECR image, with its ECR access role, a least-privilege instance role, HTTP health check, auto scaling and optional WAF.

## Usage

```hcl
module "web" {
  source            = "../../modules/aws/apprunner-service"
  name              = "web-staging"
  image_identifier  = "${module.ecr.repository_url}:1.4.2"
  port              = 3000
  health_check_path = "/api/health"
  runtime_environment_variables = {
    NODE_ENV = "production"
  }
  runtime_environment_secrets = {
    DATABASE_URL = module.secrets.secret_arns["database-url"]
    AUTH_SECRET  = module.secrets.secret_arns["auth-secret"]
  }
  kms_key_arn     = module.kms.key_arn
  waf_web_acl_arn = aws_wafv2_web_acl.office_only.arn # IP restriction, see below
}
```

## Security defaults

- Image only from private ECR, pulled with a dedicated access role (`build.apprunner.amazonaws.com` + `AWSAppRunnerServicePolicyForECRAccess`).
- Secrets only as Secrets Manager or SSM parameter ARNs in `runtime_environment_secrets` (values that are not ARNs are rejected). The instance role (`tasks.apprunner.amazonaws.com`) may call `secretsmanager:GetSecretValue` and `ssm:GetParameters` on exactly those ARNs (JSON key suffixes stripped), plus `kms:Decrypt` on `kms_key_arn`.
- Plain environment variables whose names end in `SECRET`, `PASSWORD`, `TOKEN` or `KEY` (case-insensitive) are rejected unless listed in `plaintext_env_allowlist` (for genuinely public keys such as a maps or publishable key).
- Customer-managed key for the service when `kms_key_arn` is set (changing it replaces the service).
- Automatic redeploys on image push are off by default (`auto_deployments_enabled`).

## IP restriction (WAF)

An App Runner public endpoint has no security group and cannot be IP-restricted on its own. To limit access, create a regional WAFv2 web ACL (default action block, an allow rule on an IP set) and pass its ARN as `waf_web_acl_arn`; the module adds the `aws_wafv2_web_acl_association`. The alternative (and the default) is `publicly_accessible = false` with a VPC interface endpoint (private access only).

## Scaling and health

- `min_size` provisioned instances (billed for memory while idle), scale out to `max_size` at `max_concurrency` concurrent requests per instance.
- HTTP health check on `health_check_path` (`health_check_interval`, `health_check_timeout`, `healthy_threshold`, `unhealthy_threshold`).
- Outbound traffic to private resources (a database) through `vpc_connector_arn`.
- Optional X-Ray tracing (`observability_enabled`).

## Local emulator (Floci)

Not run on the emulator (App Runner is not emulated). Verified offline by `terraform test` with a mock provider (7 runs).

## Inputs

| Name | Type | Default | Description |
|---|---|---|---|
| `name` | `string` | required | Service name (4-32 characters; also names the roles and the auto scaling configuration). |
| `image_identifier` | `string` | required | ECR image URI with a tag or digest, e.g. <registry>/<repo>:<tag> (module ecr-repository output repository_url). |
| `port` | `number` | `3000` | Port the container listens on. |
| `start_command` | `string` | `null` | Override of the image's start command (null keeps the image default). |
| `cpu` | `number` | `1024` | vCPU units per instance (256, 512, 1024, 2048 or 4096). |
| `memory` | `number` | `2048` | Memory in MB per instance (512 to 12288, valid for the chosen cpu). |
| `runtime_environment_variables` | `map(string)` | `{}` | Plain (non-secret) environment variables. Keys ending in SECRET, PASSWORD, TOKEN or KEY are rejected unless listed in plaintext_env_allowlist; pass secrets in runtime_environment_secrets. |
| `plaintext_env_allowlist` | `list(string)` | `[]` | Keys allowed in runtime_environment_variables despite a secret-looking name (e.g. a public publishable key). |
| `runtime_environment_secrets` | `map(string)` | `{}` | Secret environment variables: name => Secrets Manager secret ARN or SSM parameter ARN. The instance role may read only these ARNs. |
| `health_check_path` | `string` | `"/"` | HTTP health check path. |
| `health_check_interval` | `number` | `10` | Seconds between health checks (1-20). |
| `health_check_timeout` | `number` | `5` | Health check timeout in seconds (1-20). |
| `healthy_threshold` | `number` | `1` | Consecutive successes before an instance is healthy (1-20). |
| `unhealthy_threshold` | `number` | `5` | Consecutive failures before an instance is unhealthy (1-20). |
| `min_size` | `number` | `1` | Minimum provisioned instances (1-25). |
| `max_size` | `number` | `3` | Maximum instances (1-25). |
| `max_concurrency` | `number` | `100` | Concurrent requests per instance before scaling out (1-200). |
| `auto_deployments_enabled` | `bool` | `false` | Redeploy automatically when the image tag is pushed again. |
| `publicly_accessible` | `bool` | `false` | Public endpoint. Default private (reachable only through a VPC interface endpoint); set `true` explicitly for a public service, ideally with `waf_web_acl_arn`. |
| `vpc_connector_arn` | `string` | `null` | VPC connector for outbound traffic to private resources (e.g. a database). Null uses the default public egress. |
| `kms_key_arn` | `string` | `null` | Customer-managed KMS key: encrypts the service's stored source and decrypts the given secrets (module kms-key output key_arn). Changing it replaces the service. |
| `observability_enabled` | `bool` | `false` | Create an observability configuration with AWS X-Ray tracing. |
| `waf_web_acl_arn` | `string` | `null` | Regional WAFv2 web ACL to associate (the only way to IP-restrict a public App Runner endpoint). |
| `additional_instance_policy_arns` | `list(string)` | `[]` | Extra managed policies for the instance role (application AWS API access). |
| `tags` | `map(string)` | `{}` | Tags applied to every resource. |

## Outputs

| Name | Description |
|---|---|
| `service_arn` | Service ARN. |
| `service_id` | Service ID. |
| `service_url` | Public HTTPS URL of the service (health check: GET service_url + health_check_path). |
| `status` | Service status (RUNNING when healthy). |
| `access_role_arn` | ECR access role ARN. |
| `instance_role_name` | Instance role name, to attach further least-privilege policies. |

## Tests

`terraform test` in this directory runs offline plan tests with a mock AWS provider (no emulator or credentials): HTTP health check path, secrets only as ARNs with a least-privilege instance policy, rejection of secret-looking plain variables (and the allowlist), the access role's trust principal, ECR-only images and the WAF association.
