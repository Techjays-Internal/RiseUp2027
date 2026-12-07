# Platform: several long-running services on ECS Fargate

## Use this when (evidence)
- Several services run continuously and talk to each other: a Compose file with several app
  services, workers, a database and a cache (example: `example-voting-app`, five services), or a
  small set of Kubernetes manifests without Kubernetes-specific needs.
- Each service has its own image (Dockerfile path), or infra-pilot generates one for a
  source-only service.
- This is infra-pilot's default AWS runtime (`serverless-container`, ARM64 Fargate).

## Modules
| Need | Module |
|---|---|
| Network | `vpc-network` (`public_subnets = true` when anything is public; `nat_gateway_per_az` in staging) |
| Cluster | `ecs-cluster` (label `ecs_cluster`) |
| Each service | `ecs-service` (`desired_count`, `cpu`, `memory`, `secrets`, `autoscaling_*`, Service Connect) |
| Public services | `alb-load-balancer` per public service (`cloudfront_only` in staging), one `cloudwatch-alarms`, `cloudwatch-dashboard` |
| Datastores | `rds-database`, `elasticache-redis` (managed, the default) or a container datastore with `datastore_secrets` |
| Queues, topics, buckets, tables | `sqs-queue`, `sns-topic`, `s3-bucket`, `dynamodb-table` |

Every service that talks to a datastore receives its address (lesson P44,
`docs/plan-reviews/example-voting-app-2026-12-04.md`).

## dev vs staging (built-in staging profile)
| Setting | dev | staging | Rule |
|---|---|---|---|
| NAT gateways | one shared | one per AZ | ENV-005 |
| Application replicas | 1 | at least 2 (container datastores stay at 1) | ENV-004 |
| Task size | cpu 256 / memory 512 | at least 512 / 1024 | ENV-008 |
| Autoscaling | none | 2 to 4 tasks, CPU target tracking | ENV-009 |
| RDS | single-AZ, no deletion protection | Multi-AZ, deletion protection, backups >= 7 days, storage autoscaling | ENV-001/002/003/010 |
| Logs | module default | at least 365 days | ENV-006 |
| Public entry | ALB on HTTP (dev accepted risk) | HTTPS via CloudFront; ALB accepts only CloudFront | ENV-007 |

The review renders this table from the profile ("How this environment differs from dev").
Verified live on 5 Dec: `docs/runs/static-site-staging-2026-12-05/`.

## Health check
Every public service through its endpoint and `health_path`, and internal services through the
cluster (DECISIONS.md "Verify internal services, not only public URLs"). Expect `n/n healthy`.

## Teardown caveats
- infra-pilot turns ALB deletion protection off before a destroy; RDS deletion protection
  (staging) needs an approved change first.
- ECR images and the state bucket remain (they are not in the plan).
- A destroy that stops halfway is re-run, never followed by a cleanup (`01-role-and-never.md` N14).
