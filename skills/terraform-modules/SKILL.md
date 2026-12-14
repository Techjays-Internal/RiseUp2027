---
name: terraform-modules
description: Compose Terraform for AWS or Google Cloud from infra-pilot's own hardened module library (modules/aws/*, modules/gcp/*) instead of raw resources. Use when writing or reviewing a Terraform root in this repository (deployments/*/terraform, examples/*), when asked which module covers a need, what inputs or outputs a module has, how to add an environment, or how secrets, tags and encryption must be wired.
version: 2.1.0
---

# terraform-modules: build deployments from the module library

The library is the only approved way to create infrastructure here. Each module is small, single-purpose,
private by default, encrypted, tagged and tested on the local emulators. The same rules are enforced on the
AI generator by `internal/prompts/generate.md` and by the guard, scanners and Conftest policies; this skill
lets a human or Claude Code follow them by hand.

## Files in this skill
- `MODULES.md`: index of every module (path, purpose, required and notable inputs, outputs, tests).
  Generated: run `scripts/gen-module-index.py` after changing a module (`--check` fails if stale).
- `examples/static-site/`: a real spec (`deploy.yaml`) and the Terraform generated from it (`main.tf`):
  ECS Fargate service behind a public ALB.
- `examples/ecs-rds/`: second worked example (spring-petclinic): ECS Fargate service + managed RDS
  PostgreSQL, the password passed through `secretsmanager-secrets` and the service's `secrets` input.
  Both examples use relative module sources and a `providers.tf` with `region = var.region`, and are
  checked by `scripts/ci-validate.sh` (fmt + init -backend=false + validate) like every other root.
- Environment roots: `examples/dev` and `examples/staging` (same modules, different variables; see their README).

## Before writing anything
1. Find the module in `MODULES.md`. Then read that module's `variables.tf` and `outputs.tf`: they are the
   source of truth. Never assume an input or output exists.
2. Use only declared inputs with their declared types, and only declared outputs.

## Rules
1. **Sources, in order of preference** (say which tier you used and why):
   - Tier 1, library: `MODULES/<cloud>/<name>` in generated roots (infra-pilot rewrites it), or a relative
     path such as `../../modules/aws/vpc-network` in hand-written roots. No `version`.
   - Tier 2, allowlisted registry module with one exact version (`version = "1.2.3"`), only for a capability
     the library lacks.
   - Tier 3, raw provider resources, only when neither covers the need: `resource` blocks named
     `custom_<purpose>`, in `custom.tf`, flagged for extra review.
   No git, URL or arbitrary local-path sources.
2. **Generated `main.tf` holds only** `module`, `locals`, `output`, one `variable "images"` and (for
   functions) one `variable "function_packages"`. No `resource`, `data`, `provider`, `terraform`, `backend`
   or `moved` blocks: `providers.tf` and the backend are generated for the target cloud.
   Hand-written environment roots (`examples/*`) may add `providers.tf`/`versions.tf`, a partial
   `backend "s3" {}` and typed, described `variable` blocks.
3. **Encryption**: one `kms-key` module (label `kms`); pass its key (`kms_key_arn` on AWS, `kms_key_name`
   on GCP) to every module that accepts one.
4. **Network**: one `vpc-network` module (label `network`) named after the app. On real AWS with a public
   service set `public_subnets = true`; workloads and databases stay in `subnet_ids` (private), load
   balancers use `public_subnet_ids`.
5. **Tags**: `locals { tags = { app = "<app>", environment = "<env>", managed-by = "infra-pilot" } }`
   passed as `tags = local.tags` (AWS) or `labels = local.tags` (GCP) to every module that accepts it.
6. **Labels**: snake_case of the service name; fixed labels `kms`, `network`, `cluster` (Kubernetes),
   `ecs_cluster` (ECS), `api` (HTTP API for functions), `secrets`, `datastore_secrets`.
7. **Secrets** never appear as plain values or plain environment:
   - `secretsmanager-secrets` (AWS) / `secretmanager-secrets` (GCP), two instances so a composed value
     never references its own module: `datastore_secrets` (generated passwords for container datastores)
     and `secrets` (spec secrets plus composed values such as `"<db>-url" = module.<db>.connection_url`).
   - Services receive them only through the module's secret input (`secrets = { ENV = module.secrets.arns["key"] }`
     on `ecs-service`), never through `environment`.
   - Never write a secret value into `deploy.yaml`, a `.tf` file or a tfvars file. `.env` is never read.
8. **Region and zones are never hard-coded in modules.** AWS modules take the region from the provider;
   `vpc-network` derives its zones from `data.aws_availability_zones` (`az_count`, default 2) unless `azs` is
   passed. GCP modules default `region`/`location`/`zone` to the provider's settings. Roots choose the region
   (`provider "aws" { region = var.region }` with no default, or the target region in `deploy.yaml`).
9. **Production shape is opt-in through inputs, not new code**: `nat_gateway_per_az`, `multi_az`,
   `deletion_protection`, `backup_retention_days`, `desired_count >= 2`, longer `log_retention_days`,
   `recovery_window_in_days`. A new environment is a new root that composes the same modules with
   different values (see `examples/staging`).
10. **No security exceptions for Tier 2/3**: private by default, encrypted with the app key,
    least-privilege. Exceptions only through `accepted_risks` in `infra-pilot.yaml`, with a written reason and
    the engineer's agreement.

## Runtime to module map
| Runtime | AWS | GCP |
|---|---|---|
| serverless-container | `ecs-cluster` + one `ecs-service` per service (+ `alb-load-balancer` per public service on real AWS, + one `cloudwatch-alarms` when a service is public) | `cloudrun-service` per service |
| vm | `ec2-instance` per service (+ `alb-load-balancer`) | `compute-instance` per service |
| kubernetes | `eks-cluster` + `eks-workload` per service | `gke-cluster` + `gke-workload` per service |
| function | `lambda-function` per function + one `apigateway-http-api` | `cloudfunctions-function` per function |
| datastores | `rds-database`, `elasticache-redis` (managed) | `cloudsql-database` (managed) |
| resources | `sqs-queue`, `sns-topic`, `s3-bucket`, `cloudfront-distribution`, `dynamodb-table`, `sagemaker-endpoint`, `ecr-repository` | `pubsub-topic`, `gcs-bucket`, `cloudcdn-backend`, `vertexai-endpoint`, `artifactregistry-repository` |

## Root outputs (contract used by health checks)
`endpoints` (service => URL or host:port), `cluster_name`, `kubeconfig` (sensitive, Kubernetes), `namespace`
(`module.network.namespace_name` on AWS).

## Checks before handing over
```bash
terraform fmt -recursive <root>
terraform -chdir=<root> init -backend=false && terraform -chdir=<root> validate
```
Then let `infra-pilot plan` run the controls (TFLint, Checkov, Trivy, gitleaks, Conftest) and the AI review.
Never run `terraform apply` or `destroy`: a project hook blocks it and the engineer owns the apply.

## Changelog
- 2026-12-14 v2.1.0: second worked example (`examples/ecs-rds`); examples use relative sources and are validated in CI.
- 2026-12-05 v2.0.0: first version shipped in the repository (module index, examples, region/AZ rules).
