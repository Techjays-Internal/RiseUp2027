# Environment roots: dev and staging

Two Terraform roots that deploy the same small reference app from the module library, one per
environment. They show how a new environment is added: a new thin root that composes the same modules
with different values. No module code changes between environments.

```
examples/
  _reference-app/   shared composition (module): KMS -> VPC -> ECS cluster -> ALB -> ECS service, RDS + Secrets Manager
  dev/              root: cheapest working shape, disposable
  staging/          root: production-shaped, protected
```

**Why a shared module with two thin roots:** the composition (which modules, how they are wired, how the
database URL reaches the service as a secret) is written once in `_reference-app/main.tf`. Each root's
`main.tf` is a single `module "app"` block whose arguments *are* the environment definition, so
`diff dev/main.tf staging/main.tf` shows every difference and nothing else. Each root keeps its own state,
backend key and provider configuration, so environments cannot affect each other.

## Architecture

| Module | Library source | Role |
|---|---|---|
| `kms` | `modules/aws/kms-key` | One customer-managed key: logs, secrets, database storage |
| `network` | `modules/aws/vpc-network` | Private subnets (tasks, database), public subnets (ALB, NAT), flow logs |
| `ecs_cluster` | `modules/aws/ecs-cluster` | Fargate cluster |
| `alb` | `modules/aws/alb-load-balancer` | Internet-facing ALB, HTTPS when `certificate_arn` is set |
| `db` | `modules/aws/rds-database` | PostgreSQL in private subnets, encrypted, generated password |
| `secrets` | `modules/aws/secretsmanager-secrets` | `db-url` secret composed from the database connection URL |
| `web` | `modules/aws/ecs-service` | Fargate service behind the ALB; gets `DATABASE_URL` only as a secret |

Region and availability zones are not hard-coded anywhere: the root's `region` variable has **no default**,
and `vpc-network` takes the first `az_count` available zones of that region.

## dev vs staging

| Setting | dev | staging |
|---|---|---|
| Availability zones (`az_count`) | 2 | 3 |
| NAT gateways (`nat_gateway_per_az`) | 1 shared | 1 per zone (3) |
| ALB deletion protection | off | on |
| ECS tasks (`desired_count`) | 1 | 2 (spread across zones) |
| Task size (CPU / MiB) | 256 / 512 | 512 / 1024 |
| Log retention (service and flow logs) | 14 days | 90 days |
| RDS instance class / storage | `db.t4g.micro` / 20 GiB | `db.t4g.small` / 50 GiB |
| RDS Multi-AZ | off | on |
| RDS deletion protection (final snapshot on destroy) | off (no snapshot) | on (snapshot kept) |
| RDS backup retention | 1 day | 7 days |
| KMS key deletion window | 7 days | 30 days |
| Secrets recovery window | 0 (delete now) | 7 days |
| Planned resources (emulator plan, us-east-1) | 44 | 54 |

Both: encrypted everything with the app key, tasks and database in private subnets, the database URL
passed only as a Secrets Manager secret, tags `app`, `environment`, `managed-by`.

## Inputs (each root)

| Name | Type | Default | Description |
|---|---|---|---|
| `region` | `string` | required | AWS region, e.g. `eu-west-1`. Zones are derived from it. |
| `app` | `string` | `"refapp"` | Application name; prefix of every resource name. |
| `image` | `string` | `"public.ecr.aws/nginx/nginx:1.29-alpine"` | Container image of the web service (port 80). |
| `allowed_cidrs` | `list(string)` | `["0.0.0.0/0"]` | Client CIDRs allowed to reach the ALB. |
| `certificate_arn` | `string` | `null` | ACM certificate for HTTPS. Set it for staging. |
| `alb_access_logs_bucket` | `string` | `null` | Existing bucket with the ELB log-delivery policy (SSE-S3) for ALB access logs. Set it for staging. |

Outputs: `url`, `cluster_name`, `service_name`, `db_address`, `database_url_secret_arn`.

## Plan, apply, destroy

State lives in S3 with native locking (partial backend configuration). Per root:

```bash
cd examples/dev                     # or examples/staging
cp backend.hcl.example backend.hcl  # fill in the state bucket, key and region (keep it out of git)
cp terraform.tfvars.example terraform.tfvars   # set region (and certificate/log bucket for staging)

terraform init -backend-config=backend.hcl
terraform plan -out=tfplan          # review the plan
terraform apply tfplan              # a human runs this, after reviewing the plan
terraform destroy                   # a human runs this
```

- Staging has deletion protection on the ALB and the database: set `alb_deletion_protection` and
  `db_deletion_protection` to `false` in `staging/main.tf` and apply that first, or destroy will fail by design.
  The database keeps a final snapshot.
- In this repository AI agents never run `apply` or `destroy` (a hook blocks it); infra-pilot deployments go
  through `infra-pilot apply`, which requires a human to type the approval.
- Validate without credentials or a backend:
  `terraform init -backend=false && terraform validate`.

## Adding another environment (for example prod)

Copy `staging/` to `prod/`, change `environment = "prod"`, the backend `key`, and the sizes. Nothing else.
