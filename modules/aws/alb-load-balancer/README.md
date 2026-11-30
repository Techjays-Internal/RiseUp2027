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
- Ingress limited to `allowed_cidrs`; egress only to the target port.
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
| `allowed_cidrs` | `list(string)` | `[]` | Client CIDRs allowed to reach the listener. For an internet-facing ALB this is usually ["0.0.0.0/0"]; keep it narrow otherwise. |
| `certificate_arn` | `string` | `null` | ACM certificate ARN. When set, HTTPS (TLS 1.2+) serves traffic and HTTP redirects to HTTPS. |
| `target_type` | `string` | `"ip"` | ip (ECS awsvpc tasks) or instance (EC2). |
| `target_port` | `number` | required | Port the targets listen on. |
| `target_ids` | `list(string)` | `[]` | Static targets to register (instance IDs or IPs). ECS services register themselves instead. |
| `health_check_path` | `string` | `"/"` | HTTP path the target group health check calls. |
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

`terraform test` in this directory runs against the local emulator (`AWS_ENDPOINT_URL=http://localhost:4566`), applies the module, checks its outputs and destroys everything.
