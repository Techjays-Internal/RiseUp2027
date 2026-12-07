# Plan review: static-site, staging environment (8 Dec 2026)

**What this shows:** the single command builds a production-shaped staging environment from the same
modules as dev. Command (plan only, nothing applied):
`infra-pilot plan ../test-repos/static-site --app static-site --env staging` → `deployments/static-site-staging/`
(committed). Real AWS sandbox account, us-east-1; account ID redacted.

## Engineer's review notes

| Check | Staging profile requires | In the generated plan | Verdict |
|---|---|---|---|
| NAT gateways | one per availability zone | `nat_gateway_per_az = true`, 2 × `aws_nat_gateway` | ✅ |
| Replicas | ≥ 2 tasks across zones | `desired_count = 2` | ✅ |
| Autoscaling | 2 → 4 tasks | `autoscaling_max_count = 4`, scaling target + policy | ✅ |
| HTTPS front door | CloudFront in front of public services | `cloudfront-distribution` module, ALB `cloudfront_only = true` | ✅ |
| Deletion protection | on for the ALB | `deletion_protection = true` | ✅ |
| Environment gate | ENV-001…ENV-008 on the plan | `environment passed, 0 findings` | ✅ |
| Gates | 0 blocking | 0 blocking · 16 accepted (staging-scoped register entries) · 1 advisory | ✅ |

**Corrected / questioned AI output:** the AI drafted the spec with an empty scanner profile (port 8080,
health path `/` and "static site" are defaults, not facts) and said so in its own notes; before an
apply the engineer must confirm the port and health path in the repository. The AI also chose
`serverless-container` (ECS behind ALB + CloudFront) over the target's `function` runtime because there
is no function handler — accepted, as a static file server is not a function. Not applied: this record
proves the staging path end to end up to approval; the Week 1 live staging test ran on 5 Dec.

## Agent output (review summary, unedited except redaction)

# Deployment review: static-site-staging (staging)

| | |
|---|---|
| Run | `20261208T132030Z` |
| Target | aws / function |
| Plan fingerprint | `3bda67a924e6be7c` |

## Plan

```
Plan: 53 to create, 0 to update, 0 to replace, 0 to delete.
Resources by type:
  aws_appautoscaling_policy                     1
  aws_appautoscaling_target                     1
  aws_cloudfront_cache_policy                   1
  aws_cloudfront_distribution                   1
  aws_cloudfront_response_headers_policy        1
  aws_cloudwatch_dashboard                      1
  aws_cloudwatch_log_group                      2
  aws_cloudwatch_metric_alarm                   7
  aws_default_security_group                    1
  aws_ecs_cluster                               1
  aws_ecs_service                               1
  aws_ecs_task_definition                       1
  aws_eip                                       2
  aws_flow_log                                  1
  aws_iam_role                                  3
  aws_iam_role_policy                           2
  aws_internet_gateway                          1
  aws_kms_alias                                 1
  aws_kms_key                                   1
  aws_lb                                        1
  aws_lb_listener                               1
  aws_lb_target_group                           1
  aws_nat_gateway                               2
  aws_route_table                               3
  aws_route_table_association                   4
  aws_security_group                            2
  aws_service_discovery_private_dns_namespace   1
  aws_service_discovery_service                 1
  aws_subnet                                    4
  aws_vpc                                       1
  aws_vpc_security_group_egress_rule            1
  aws_vpc_security_group_ingress_rule           1
```

## Automated controls

| Control | Result | Findings |
|---|---|---|
| app-secrets | passed | 0 |
| checkov | findings | 10 |
| conftest | passed | 0 |
| environment | passed | 0 |
| gitleaks | passed | 0 |
| infracost | skipped | 0 |
| tflint | passed | 0 |
| trivy | findings | 7 |

**Blocking: 0 · Accepted (risk register): 16 · Advisory: 1**

## AI risk review

**Risk: low · Recommendation: approve with caution**

This is a create-only plan with 53 new resources and nothing changed or destroyed. It deploys the placeholder 'web' service as an ECS Fargate service (2 tasks, 512 CPU / 1024 MiB) behind an internet-facing ALB. CloudFront (web-cdn) sits in front of the ALB and serves HTTPS using the default certificate. It also creates a new VPC with public and private subnets, two NAT gateways, flow logs, a KMS key, autoscaling, service discovery and CloudWatch alarms and a dashboard.

**Key changes**

- aws_ecs_cluster, aws_ecs_service, aws_ecs_task_definition: Fargate service 'web' with 2 replicas at cpu 512 / memory 1024, plus autoscaling target and policy
- aws_lb, aws_lb_listener, aws_lb_target_group: internet-facing ALB in front of 'web'; per the spec it accepts only CloudFront
- aws_cloudfront_distribution with cache and response headers policies: CDN 'web-cdn' with the ALB as its origin
- aws_vpc, aws_subnet (4), aws_nat_gateway (2), aws_eip (2), aws_internet_gateway, route tables, aws_flow_log: new network
- aws_kms_key/aws_kms_alias, aws_iam_role (3), aws_iam_role_policy (2), aws_security_group (2): encryption, IAM roles and network access controls
- aws_cloudwatch_metric_alarm (7), aws_cloudwatch_dashboard, aws_cloudwatch_log_group (2): monitoring

**Concerns**

| Severity | Area | Issue | Recommendation |
|---|---|---|---|
| medium | web | The spec notes say the scanner profile was empty. 'web' is a placeholder that assumes the repository is a static site with its files at the root ('.'), served by a generated Dockerfile. If the site needs a build step (for example writing to dist/ or build/), the container may serve the wrong content or fail the '/' health check. | Before applying, confirm the repository really is a static site with files at the root, or add a build stage and output folder and rescan. |
| low | web | The spec notes contradict each other on the port: one says the generated image serves on port 80, another says port 80 maps to 8080 because the container runs as non-root. The spec itself declares port 8080. If the image actually listens on 80, the target group health checks will fail. | Check that the generated Dockerfile's web server listens on 8080. |
| low | aws_cloudfront_distribution.this_5f39e929059bfca7cc75a18225dbbda5 | There is an advisory (not accepted) trivy finding, AWS-0010: CloudFront access logging is not configured. This is the same gap as the accepted CKV_AWS_86 finding. | Either add AWS-0010 to the risk-acceptance register alongside CKV_AWS_86, or enable access logging on the distribution. |

_Rationale:_ The plan creates new resources only, matches the spec (one public service behind CloudFront, no datastores) and has no unaccepted blocking findings. The caution is because the service definition rests on unconfirmed assumptions about the repository and the container port.
