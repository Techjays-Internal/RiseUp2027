# Application Load Balancer (`aws/alb-load-balancer`)

Application Load Balancer in front of ECS services (target type `ip`) or EC2 instances (`instance`), with its own security group, one target group and an HTTPS (or HTTP) listener.

## Usage

```hcl
module "alb" {
  source        = "../../modules/aws/alb-load-balancer"
  name          = "shop-web"
  vpc_id        = module.network.vpc_id
  subnet_ids    = module.network.subnet_ids
  allowed_cidrs = ["10.40.0.0/16"]
  target_type   = "ip"
  target_port   = 8080
  tags          = local.tags
}
```

## Security defaults

- Internal by default; `internet_facing = true` must be set explicitly.
- Invalid HTTP header fields are dropped (`drop_invalid_header_fields`).
- HTTPS listener with `ELBSecurityPolicy-TLS13-1-2-2021-06` when a certificate is provided; HTTP then only redirects to HTTPS.
- Deletion protection on by default; tests and disposable environments set `deletion_protection = false`.
- Ingress limited to `allowed_cidrs` (empty by default, so nobody); egress only to the target port inside the VPC. For a dev or demo endpoint, pass operator addresses supplied at deploy time (e.g. a root variable set through `TF_VAR_operator_cidrs`) instead of `0.0.0.0/0`, and never commit them.
- `health_check_path` should be a cheap liveness route (e.g. `/health/liveliness` for LiteLLM), not `/` when `/` renders documentation.
- Access logs to an S3 bucket when `access_logs_bucket` is set.

## Local emulator (Floci)

Created through the ELB v2 API and verified by `terraform test` (2 runs). Routing real traffic through the emulated load balancer to targets was not tested.

## Scanner notes

Trivy AWS-0054 (plain HTTP listener) fires when no certificate is passed; that is the local-only mode, and production passes `certificate_arn`.

## Inputs

| Name | Type | Default | Description |
|---|---|---|---|
| `name` | `string` | required | Load balancer name (max 32 characters are used). |
| `vpc_id` | `string` | required | VPC (module vpc-network output vpc_id). |
| `subnet_ids` | `list(string)` | required | Subnets in at least two availability zones. Public subnets when internet_facing is true. |
| `internet_facing` | `bool` | `false` | Expose the load balancer to the internet. Default is internal only. |
| `allowed_cidrs` | `list(string)` | `[]` | Client IPv4 CIDRs allowed to reach the listener. Empty (default) admits nobody. Keep it to the clients that need access (e.g. operator addresses supplied at deploy time); use ["0.0.0.0/0"] only for a deliberately public endpoint, or cloudfront_only behind CloudFront. |
| `cloudfront_only` | `bool` | `false` | Accept listener traffic only from CloudFront (AWS-managed prefix list com.amazonaws.global.cloudfront.origin-facing) instead of allowed_cidrs. Use behind a cloudfront-distribution: viewers get HTTPS from CloudFront even without a domain and cannot bypass it. |
| `certificate_arn` | `string` | `null` | ACM certificate ARN. When set, HTTPS (TLS 1.2+) serves traffic and HTTP redirects to HTTPS. |
| `target_type` | `string` | `"ip"` | ip (ECS awsvpc tasks) or instance (EC2). |
| `target_port` | `number` | required | Port the targets listen on. |
| `target_ids` | `list(string)` | `[]` | Static targets to register (instance IDs or IPs). ECS services register themselves instead. |
| `health_check_path` | `string` | `"/"` | HTTP path the target group health check calls: a cheap liveness route of the application (for example /health/liveliness for LiteLLM), not a page that renders documentation or calls dependencies. |
| `access_logs_bucket` | `string` | `null` | S3 bucket for access logs (module s3-bucket). Null disables access logs; set it in every non-test environment. |
| `deletion_protection` | `bool` | `true` | Protect the load balancer from deletion. Disable only for disposable environments and tests. |
| `tags` | `map(string)` | `{}` | Tags applied to every resource. |

## Outputs

| Name | Description |
|---|---|
| `dns_name` | DNS name of the load balancer (health check: GET http(s)://<dns_name>/<path>). |
| `arn` | Load balancer ARN. |
| `target_group_arn` | Target group ARN, for ECS service load_balancer blocks or attachments. |
| `security_group_id` | Load balancer security group; allow it as a source on the targets' security group. |

## Tests

`tests/listener_access.tftest.hcl` plans the listener access rules offline with a mock provider: `terraform test -filter=tests/listener_access.tftest.hcl`, with no emulator or credentials. `tests/alb-load-balancer.tftest.hcl` runs against the local emulator (`AWS_ENDPOINT_URL=http://localhost:4566`), applies the module, checks its outputs and destroys everything.
