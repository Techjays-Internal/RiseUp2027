# Environments: dev and staging

One command, `infra-pilot deploy`, deploys every environment from the same module library
(`modules/aws/*`). A dev deployment is short-lived and as cheap as possible. A staging deployment
has the shape production would have: zone-redundant network and services, protected and
backed-up data, and HTTPS for viewers. The only difference between them is the environment
profile in `infra-pilot.yaml` / `infra-pilot.aws.yaml` (`environments:`).

## Inputs

| Input | dev | staging |
|---|---|---|
| Command | `infra-pilot deploy <repo>` (`--env dev` is the default) | `infra-pilot deploy <repo> --env staging` |
| Config file | `infra-pilot.aws.yaml` (launcher flag `--aws`), or `infra-pilot.yaml` for the emulators | same file |
| Profile | `environments.dev`: no requirements beyond the module defaults (today's behaviour) | `environments.staging` (values below) |
| Deployment folder | `deployments/<app>/` (unchanged) | `deployments/<app>-staging/` |
| Spec | Drafted by the AI from the scan, then reviewed | Derived from the reviewed dev spec `deployments/<app>/deploy.yaml` (same services, images and modules), raised to the staging profile. Without a dev spec, the AI drafts one and the profile is applied the same way. |
| State key (S3, native lock) | `<app>/dev/terraform.tfstate` | `<app>-staging/staging/terraform.tfstate` |
| Resource names and `app` tag | `<app>` | `<app>-staging` |
| `environment` tag | `dev` | `staging` |
| Accepted risks | entries listing `dev` | only entries listing `staging`. The dev-only exceptions (single-AZ database, no deletion protection, open HTTP load balancer, Lambda code signing, ...) do not apply. |
| AWS credentials | profile `infra-pilot` (`aws login --profile infra-pilot`) | same |
| State bucket | `INFRA_PILOT_STATE_BUCKET`, else `targets.aws.state_bucket`, else `infra-pilot-state-<account-id>-<region code>`. The account ID comes from `aws sts get-caller-identity`, and nothing account-specific is committed. | same bucket, different key |
| Approval | type `yes` (or a delegation within an active, expiring `approval.delegations` grant that lists `dev`) | type `yes` (or a grant that lists `staging`); the approval is bound to the plan fingerprint. A `prod` environment is never delegated. |

## What differs (same modules)

| Concern | dev (module defaults) | staging profile | Enforced by |
|---|---|---|---|
| NAT gateways (`vpc-network`) | one shared NAT gateway | one per availability zone (`nat_gateway_per_az = true`) | guard + gate ENV-005 |
| Application replicas (`ecs-service desired_count`) | 1 | at least 2, spread over the private subnets in two zones; container datastores stay at 1 | spec floor + guard + gate ENV-004 |
| Task size floor | cpu 256 / memory 512 | cpu 512 / memory 1024 (valid Fargate pairs) | spec floor + guard + gate ENV-008 |
| RDS Multi-AZ (`rds-database multi_az`) | false | true | guard + gate ENV-001 |
| Deletion protection (RDS, ALB) | Module defaults are on (RDS, DynamoDB, GKE, Cloud Run, ALB; RDS also takes a final snapshot, `skip_final_snapshot = false`). Committed dev roots set `deletion_protection = false` (and `skip_final_snapshot = true` for RDS) explicitly; destroy turns ALB protection off | on for both | guard + gate ENV-002 |
| RDS backup retention | 7 days | at least 7 days | guard + gate ENV-003 |
| CloudWatch log retention | 365 days | at least 365 days | guard + gate ENV-006 |
| ECS service autoscaling (`ecs-service autoscaling_max_count`) | none: fixed task count | real AWS: Application Auto Scaling between at least 2 and at least 4 tasks (CPU target tracking, 60 %); container datastores stay fixed; the emulator is exempt | guard + gate ENV-009 |
| RDS storage autoscaling (`rds-database max_allocated_storage`) | none: fixed 20 GiB | on: `max_allocated_storage` greater than `allocated_storage` | guard + gate ENV-010 |
| Public entry | internet-facing ALB on HTTP (dev accepted risk) | CloudFront distribution with HTTPS on the default `*.cloudfront.net` certificate, in front of the ALB. The ALB accepts only CloudFront's origin-facing prefix list (`alb-load-balancer cloudfront_only = true`). | spec (`cdn` resource) + guard + gate ENV-007 |

How a requirement is enforced. Each layer is deterministic, so no requirement depends on the AI
following a prompt.
1. **Spec floor:** infra-pilot raises replicas and sizes in `deploy.yaml` and adds the `cdn`
   resource, with a note for each change.
2. **Generation task:** the exact profile values go to the AI (`## Environment profile: staging`).
3. **Guard:** a generated `main.tf` that misses a requirement is rejected with a precise message,
   and the AI repairs it within the repair budget.
4. **Plan gate `environment`:** checks the resolved values in the plan JSON (module defaults and
   expressions included) and blocks approval. `ENV-*` findings can never be accepted through
   `accepted_risks`.

dev adds no profile section, guard rule or gate finding, so dev deployments behave exactly as
before.

## HTTPS without a domain (staging)
The sandbox account has no domain, so neither CloudFront nor the ALB can have an ACM
certificate. Staging therefore puts public services behind CloudFront: viewers get HTTPS (TLS) on
`https://<id>.cloudfront.net`, and the ALB is reachable only from CloudFront. The hop from
CloudFront to the ALB is still HTTP, there is no WAF or access logging yet, and the default
certificate cannot enforce TLS 1.2 as the minimum. These items are recorded as
**staging-scoped** accepted risks in `infra-pilot.aws.yaml`. The entries state the owner
(Neville), the reason (no domain in the sandbox) and the production requirement: a domain with
ACM certificates on CloudFront (TLSv1.2_2021) and on an ALB HTTPS listener, plus WAF, access logs
and origin failover. On the local emulator, staging still applies replicas, NAT, database and
retention requirements but no CloudFront front door, because the emulator has no internet-facing
ALB.

## One command for dev and staging

Each environment is one command to deploy and one to destroy. The only difference is `--env staging`.
Each command plans, runs the gates and the AI review, and stops for the engineer's approval before
anything is applied or deleted.

| Step | dev | staging |
|---|---|---|
| Deploy | `scripts/infra-pilot deploy <app> --aws` | `scripts/infra-pilot deploy <app> --aws --env staging` |
| Destroy | `scripts/infra-pilot destroy <app> --aws` | `scripts/infra-pilot destroy <app> --aws --env staging` |

`<app>` is the repository path on the first deploy (for example `../test-repos/static-site`) and the
deployment name after that (`static-site`). `--env staging` writes to `deployments/<app>-staging/` and
its own state key, so the staging and dev commands never touch each other's resources.

Recorded staging destroys (real AWS sandbox account):

| Deployment | Destroy record | What is committed |
|---|---|---|
| `static-site-staging` (5 Dec) | [`docs/runs/static-site-staging-2026-12-05/20261205T094448Z.md`](runs/static-site-staging-2026-12-05/20261205T094448Z.md) | full run record: 43/43 destroyed in 5m52s (deploy: [`20261205T092756Z.md`](runs/static-site-staging-2026-12-05/20261205T092756Z.md)) |
| `irona-staging` (11 Dec) | [`docs/approvals/irona-staging/20261211T083122Z.json`](approvals/irona-staging/20261211T083122Z.json) (apply: [`20261211T071417Z.json`](approvals/irona-staging/20261211T071417Z.json)) | typed TUI approvals; deploy ECS 2/2, ALB targets healthy; result in [`plan-reviews/irona-staging-human-2026-12-11.md`](plan-reviews/irona-staging-human-2026-12-11.md) ("destroyed") |
| `bos-staging` (11 Dec) | [`docs/approvals/bos-staging/20261211T075315Z.json`](approvals/bos-staging/20261211T075315Z.json) (apply: [`20261211T071735Z.json`](approvals/bos-staging/20261211T071735Z.json)) | typed TUI approvals; result in [`plan-reviews/bos-staging-human-2026-12-11.md`](plan-reviews/bos-staging-human-2026-12-11.md) (35/35 destroyed after a partial apply) |

For `irona-staging` and `bos-staging` only the approval records and the human plan reviews are committed.
There is no full run log (`terraform.log`) for those two destroys in `docs/runs/`.

## Deploy

```bash
# dev (unchanged)
scripts/infra-pilot deploy ../test-repos/static-site --aws

# staging: same repository, same modules, same command
scripts/infra-pilot deploy ../test-repos/static-site --aws --env staging
```

The first staging deploy derives `deployments/static-site-staging/deploy.yaml` from the reviewed
dev spec, generates Terraform under the staging profile, builds and pushes the image to
`static-site-staging/web`, plans, runs the gates (including `environment`), asks for approval,
applies and verifies through the CloudFront URL. Later runs work as for dev: `infra-pilot deploy
static-site --aws --env staging`, or `infra-pilot deploy static-site-staging --aws`.

## Teardown

```bash
scripts/infra-pilot destroy static-site --aws --env staging   # or: destroy static-site-staging --aws
scripts/infra-pilot destroy static-site --aws                 # dev only
```

A staging destroy plans the deletion of the staging state key only and asks for approval. After
approval it turns off deletion protection on the ALB and the RDS instances tagged
`app=static-site-staging`, applies the destroy, retries transient AWS dependency errors with
delete-only plans, and deletes the `static-site-staging/*` ECR repositories. Nothing tagged
`app=static-site`, and nothing under the dev state key, is in scope, so dev is never touched.

## Cost (approximate us-east-1 list prices; verify with Infracost)

| static-site | dev | staging |
|---|---|---|
| NAT gateways | 1 × ~$33/month | 2 × ~$33/month |
| ALB | ~$16/month + usage | ~$16/month + usage |
| Fargate (ARM) | 1 task 0.25 vCPU / 0.5 GB ≈ $7 | 2 tasks 0.5 vCPU / 1 GB ≈ $29 |
| Public IPv4 (NAT and ALB addresses) | ≈ $11 | ≈ $15 |
| CloudFront | none | free tier for test traffic |
| **Total, always on** | **≈ $60/month** | **≈ $125/month (about $0.17/hour)** |

A staging environment that only runs for a test should be destroyed afterwards. Every plan and
destroy prints the built-in cost estimate, and a monthly AWS budget alert is recommended so a
forgotten staging deployment is noticed early. A database adds about $25/month in staging (Multi-AZ db.t4g.micro), against about
$12/month in dev.

## Verified on real AWS (5 Dec 2026)

`static-site` was deployed with `--env staging` and destroyed with the agent:

| Check | Result |
|---|---|
| Plan | 43 resources (dev: 37); environment gate passed; 0 blocking, 16 accepted, 1 advisory |
| Shape | 2 NAT gateways, 2 tasks, CloudFront distribution in front of the ALB |
| HTTPS | `https://<id>.cloudfront.net/` returned HTTP/2 200 |
| ALB locked down | a direct request to the ALB timed out (only CloudFront's prefix list is allowed) |
| Time | deploy 16m20s (apply 5m50s, verify 8m41s); destroy 5m58s, 43/43 |
| Built-in estimate | about $4.13/day while running |

## BOS and Irona: dev and staging (11 Dec 2026)

The two internal apps from the Week 1 brief use the same command and the same profiles. The runtime
follows where each app runs today (DECISIONS.md ADR-0025). Dev was deployed on real AWS with the
engineer's typed approval. Staging was generated from the same modules and also applied with typed
approval, then destroyed the same day: Irona staging in full, BOS staging partly, because the account
hit its Elastic IP quota (see the plan reviews below and the destroy records above).

| | Irona dev | Irona staging | BOS dev | BOS staging |
|---|---|---|---|---|
| Runs today on | Vercel + Supabase | same | Docker Compose on one EC2 server | same |
| Runtime and module | ECS Fargate ARM64 behind an ALB (`ecs-service`, `alb-load-balancer`) | same, 2–4 tasks (autoscaling), NAT per zone | one EC2 host running the compose stack (`ec2-compose-host`, t4g.large, SSM only, no SSH) | same host type and compose stack (bootcamp overlay) |
| Public entry | ALB on HTTP, operator IP only | HTTPS through CloudFront (default certificate), public by the engineer's decision; the ALB accepts only CloudFront | port 80, operator IP only (the AI had opened it to `0.0.0.0/0`) | port 80, operator IP only |
| Data and settings | Supabase stays external (dummy settings in the test); secret in Secrets Manager | same | source bundle uploaded to S3 by the agent; stack settings and generated secrets in SSM Parameter Store | same |
| Protection | none (short-lived) | staging profile (ALB deletion protection) | none (short-lived) | EC2 termination protection, which `infra-pilot destroy` turns off first (`internal/pipeline/teardown.go`) |
| Status | applied 11 Dec: 48 resources, ALB target healthy, `/sign-in` 200 | applied 11 Dec (2/2 targets healthy, HTTPS 200 on `/sign-in`), destroyed the same day | applied 11 Dec: 41 resources; health: see `docs/plan-reviews/bos-human-2026-12-11.md` | partial apply 11 Dec (Elastic IP quota), destroyed 35/35 the same day |
| Folder | `deployments/irona/` | `deployments/irona-staging/` | `deployments/bos/` | `deployments/bos-staging/` |

Reviews: `docs/plan-reviews/irona-human-2026-12-11.md`, `docs/plan-reviews/bos-human-2026-12-11.md`,
`docs/plan-reviews/irona-staging-human-2026-12-11.md`, `docs/plan-reviews/bos-staging-human-2026-12-11.md`.

## Adding another environment
Add an entry under `environments:`, for example `perf: {min_replicas: 3, db_multi_az: true}`, and
scope any accepted risks to it. `--env perf` then deploys `deployments/<app>-perf/`. An unknown
`--env` value is refused, so no environment can silently get dev-shaped infrastructure under
another name.
