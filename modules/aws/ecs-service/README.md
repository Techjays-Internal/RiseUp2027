# ECS Fargate service (`aws/ecs-service`)

Fargate service with its task definition, roles, encrypted log group, secrets from Secrets Manager, service discovery or Service Connect, optional ALB target group.

## Scaling

All scaling inputs are optional; the defaults keep a fixed `desired_count` and create no autoscaling resources.

- **Autoscaling**: set `autoscaling_max_count` to turn on Application Auto Scaling (target tracking). The minimum is `autoscaling_min_count`, or `desired_count` when unset. Policies: CPU (`autoscaling_cpu_target`, default 60 %), memory (`autoscaling_memory_target`) and ALB requests per task (`autoscaling_requests_per_target` with `target_group_arn` and `autoscaling_alb_arn = module.alb.arn`). A service without its own load balancer that serves another service's traffic (a model server behind a gateway) can scale on the upstream load balancer's requests per running task of its own (`autoscaling_upstream_requests = { alb_arn, target_group_arn, requests_per_task }`: RequestCount / RunningTaskCount, per minute).
- `desired_count` stays managed by Terraform: an apply resets the running count to it, and target tracking moves it again. Set `desired_count` to the minimum.
- **Deployment safety**: `deployment_circuit_breaker = true` stops a failing deployment and rolls back; `deployment_minimum_healthy_percent` / `deployment_maximum_percent` (50 / 200) and `health_check_grace_period_seconds` (120, with a load balancer) are tunable.
- **Zones**: tasks are spread over the subnets given in `subnet_ids`; pass private subnets in two or more availability zones.

```hcl
module "web" {
  source                     = "../../modules/aws/ecs-service"
  # ...
  desired_count              = 2
  autoscaling_max_count      = 4
  deployment_circuit_breaker = true
}
```

## Security

- **Task role**: no permissions by default. `task_policy_statements` adds the application's own permissions. Validation rejects wildcard actions (`*`, `service:*`), Allow statements on `Resource = "*"`, `NotAction`/`NotResource` and `iam:PassRole` (or any `iam:` wildcard).
- **Read-only root filesystem**: set `read_only_root_filesystem = true` and list the paths the image must write in `writable_paths` (e.g. `["/tmp"]`). Each path gets an empty task-local volume. The init container that writes `config_files` always has a read-only root, and its image is pinned by digest.
- **Own security group** (`create_security_group = true`, needs `vpc_id`): the service port is open only to `ingress_from_security_group_ids`. Outbound traffic is limited to `egress_rules`, which default to HTTPS (443) only: Fargate needs that to pull images and ship logs through the NAT gateway. A rule may target a CIDR or another security group, for example a caller's egress to a private model service. The default is off, so the caller's `security_group_ids` are used unchanged.

```hcl
module "model" {
  source = "../../modules/aws/ecs-service"
  # ...
  security_group_ids              = []
  create_security_group           = true
  vpc_id                          = module.network.vpc_id
  ingress_from_security_group_ids = [module.gateway.security_group_id]
  read_only_root_filesystem       = true
}
```

## Inputs

| Name | Type | Default | Description |
|---|---|---|---|
| `name` | `string` | required | Service name. Also its DNS name: <name>.<namespace>. |
| `cluster_arn` | `string` | required | ECS cluster ARN (module ecs-cluster output arn). |
| `cluster_name` | `string` | required | ECS cluster name (module ecs-cluster output name). |
| `image` | `string` | required | Container image reference. |
| `port` | `number` | `null` | Container port the service listens on; null for workers. |
| `cpu` | `number` | `256` | Fargate CPU units (256, 512, 1024, ...). |
| `memory` | `number` | `512` | Fargate memory in MiB, valid for the chosen cpu. |
| `desired_count` | `number` | `1` | Number of tasks. |
| `command` | `list(string)` | `[]` | Optional command override. |
| `environment` | `map(string)` | `{}` | Plain, NON-SECRET environment variables. |
| `secrets` | `map(string)` | `{}` | Secret environment variables: env var name => Secrets Manager secret ARN. |
| `subnet_ids` | `list(string)` | required | Private subnets (module network output subnet_ids). |
| `security_group_ids` | `list(string)` | `[]` | Existing security groups for the tasks (e.g. module network output security_group_id). May be empty when create_security_group is true; the service needs at least one. |
| `enable_service_discovery` | `bool` | `true` | Register the service in Cloud Map so others reach it at <name>.<namespace>. |
| `namespace_id` | `string` | `null` | Cloud Map namespace (module network output namespace_id). Required when enable_service_discovery is true. |
| `read_only_root_filesystem` | `bool` | `false` | Mount the root filesystem read-only. Many off-the-shelf images need write access, so the default is false; give such images writable_paths instead of turning it off. |
| `writable_paths` | `list(string)` | `[]` | Absolute container paths that stay writable when read_only_root_filesystem is true (e.g. ["/tmp"]): each gets an empty task-local volume that lives as long as the task. |
| `log_retention_days` | `number` | `365` | Log retention in days. |
| `kms_key_arn` | `string` | `null` | Optional KMS key for log encryption. |
| `tags` | `map(string)` | `{}` | Tags applied to every resource. |
| `cpu_architecture` | `string` | `"ARM64"` | ARM64 (default: images built on Apple Silicon, and Graviton is cheaper) or X86_64. |
| `target_group_arn` | `string` | `null` | Load balancer target group to register the service in (module alb-load-balancer output target_group_arn, target_type = "ip"). |
| `config_files` | `map(string)` | `{}` | Files written into the container before it starts: absolute path => content. Each file's directory is replaced by a volume holding only the files given for it. |
| `init_image` | `string` | `"public.ecr.aws/docker/library/busybox:1.37@sha256:a7dbc319b1438115a207e11930dc4bb3e643dcb3ec0bdd694bb36cd8fad289ec"` | Image of the init container that writes config_files (needs sh and base64). |
| `service_connect_namespace` | `string` | `null` | Cloud Map namespace ARN (module vpc-network output namespace_arn) to enable ECS Service Connect: the service is reachable by its bare name and can reach others by theirs. Null disables. |
| `task_policy_statements` | `list(any)` | `[]` | Extra least-privilege IAM statements for the task role (the application's own AWS permissions), e.g. [{ Effect = "Allow", Action = ["bedrock:InvokeModel"], Resource = [<model ARNs>] }]. Rejected: wildcard actions, Allow on Resource = "*", NotAction/NotResource and iam:PassRole. |
| `create_security_group` | `bool` | `false` | Create a security group for this service only: ingress on port from ingress_from_security_group_ids, egress only as listed in egress_rules. It is added to security_group_ids. Needs vpc_id. |
| `vpc_id` | `string` | `null` | VPC of the service (module vpc-network output vpc_id). Required when create_security_group is true. |
| `ingress_from_security_group_ids` | `list(string)` | `[]` | Security groups allowed to reach the service port (e.g. the load balancer's or a calling service's security_group_id). Used only with create_security_group; empty = no ingress at all. |
| `egress_rules` | `list(object({` | `[{ description = "HTTPS: image pull, logs, AWS APIs", port = 443, cidr_ipv4 = "0.0.0.0/0" }]` | Outbound TCP rules of the created security group: { description, port, cidr_ipv4 or security_group_id }. Default: HTTPS (443) only, which Fargate needs to pull images and ship logs through the NAT gateway. Used only with create_security_group. |
| `autoscaling_max_count` | `number` | `null` | Maximum task count. Setting it turns on Application Auto Scaling for the service (target tracking); null (default) = fixed desired_count, no autoscaling resources. |
| `autoscaling_min_count` | `number` | `null` | Minimum task count when autoscaling is on (null = desired_count). Must not exceed autoscaling_max_count. |
| `autoscaling_cpu_target` | `number` | `60` | Target average CPU utilisation in percent for the CPU target-tracking policy (null = no CPU policy). |
| `autoscaling_memory_target` | `number` | `null` | Target average memory utilisation in percent for a memory target-tracking policy (null = none). |
| `autoscaling_requests_per_target` | `number` | `null` | Target ALB requests per task for a request-count policy (null = none). Needs target_group_arn and autoscaling_alb_arn. |
| `autoscaling_alb_arn` | `string` | `null` | ARN of the load balancer in front of the service (module alb-load-balancer output arn); used only by the request-count policy. |
| `autoscaling_upstream_requests` | `object({alb_arn, target_group_arn, requests_per_task})` | `null` | Request-count policy for a service without its own load balancer: upstream ALB RequestCount per minute / this service's RunningTaskCount, target requests_per_task. |
| `autoscaling_scale_in_cooldown` | `number` | `300` | Seconds after a scale-in before another scale-in. |
| `autoscaling_scale_out_cooldown` | `number` | `60` | Seconds after a scale-out before another scale-out. |
| `deployment_circuit_breaker` | `bool` | `false` | Stop a deployment whose tasks keep failing and roll back to the last working task definition. false (default) = off. |
| `deployment_minimum_healthy_percent` | `number` | `50` | Lower bound of running tasks during a deployment, in percent of desired_count. |
| `deployment_maximum_percent` | `number` | `200` | Upper bound of running tasks during a deployment, in percent of desired_count. |
| `health_check_grace_period_seconds` | `number` | `120` | Seconds the service ignores load balancer health checks after a task starts (only with target_group_arn). |

## Outputs

| Name | Description |
|---|---|
| `service_name` |  |
| `task_definition_arn` |  |
| `task_role_arn` |  |
| `log_group` |  |
| `autoscaling_enabled` | Whether Application Auto Scaling manages the task count (autoscaling_max_count set). |
| `security_group_id` | The service's own security group (create_security_group = true), else null. Allow it as a source on the services this one calls. |

## Tests

`tests/hardening.tftest.hcl` (security group, read-only root, writable paths, pinned init image), `tests/task_policy.tftest.hcl` (task-role validation) and `tests/scale.tftest.hcl` plan the module offline with mock providers (`terraform test`, no emulator or credentials).
