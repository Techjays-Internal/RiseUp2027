# Deployment review: llm-gateway-demo (dev)

**Verdict: GO WITH CONDITIONS: 15 accepted risks (risk register); AI review recommends approve with caution**

| | |
|---|---|
| Run | `20261211T192225Z` |
| Target | aws / serverless-container |
| Plan fingerprint | `8bb5b2bbe1cda908` |

## Plan

```
Plan: 76 to create, 0 to update, 0 to replace, 0 to delete.
Resources by type:
  aws_appautoscaling_policy                     2
  aws_appautoscaling_target                     2
  aws_cloudwatch_dashboard                      1
  aws_cloudwatch_log_group                      3
  aws_cloudwatch_metric_alarm                   12
  aws_default_security_group                    1
  aws_ecs_cluster                               1
  aws_ecs_service                               2
  aws_ecs_task_definition                       2
  aws_eip                                       1
  aws_flow_log                                  1
  aws_iam_role                                  5
  aws_iam_role_policy                           4
  aws_internet_gateway                          1
  aws_kms_alias                                 1
  aws_kms_key                                   1
  aws_lb                                        1
  aws_lb_listener                               1
  aws_lb_target_group                           1
  aws_nat_gateway                               1
  aws_route_table                               2
  aws_route_table_association                   4
  aws_secretsmanager_secret                     2
  aws_secretsmanager_secret_version             2
  aws_security_group                            4
  aws_service_discovery_private_dns_namespace   1
  aws_service_discovery_service                 2
  aws_subnet                                    4
  aws_vpc                                       1
  aws_vpc_endpoint                              1
  aws_vpc_security_group_egress_rule            4
  aws_vpc_security_group_ingress_rule           3
  random_password                               2
```

## Automated controls

| Control | Result | Findings |
|---|---|---|
| app-secrets | passed | 0 |
| checkov | findings | 7 |
| conftest | passed | 0 |
| environment | skipped | 0 |
| gitleaks | passed | 0 |
| infracost | skipped | 0 |
| tflint | passed | 0 |
| trivy | findings | 8 |

**Blocking: 0 · Accepted (risk register): 15 · Verified false positive: 0 · Advisory: 0**

## AI risk review

**Risk: medium · Recommendation: approve with caution**

This change creates the dev deployment of llm-gateway-demo on ECS Fargate in us-east-1. It runs two services: a public LiteLLM gateway behind an internet-facing ALB, and a private Qwen model server that the gateway reaches through Cloud Map service discovery. Supporting resources are a new VPC with a NAT gateway, an S3 gateway endpoint and flow logs, two generated secrets, IAM roles, autoscaling, and CloudWatch alarms plus a dashboard. Nothing is updated, replaced or deleted.

**Key changes**

- aws_ecs_cluster, aws_ecs_service x2, aws_ecs_task_definition x2: the gateway and model services
- aws_lb, aws_lb_listener, aws_lb_target_group: the gateway's internet-facing entry point (the spec says it is limited to operator CIDRs)
- aws_vpc, aws_subnet x4, aws_nat_gateway, aws_eip, aws_internet_gateway, aws_vpc_endpoint, aws_flow_log: new network
- aws_security_group x4 with 3 ingress and 4 egress rules: service isolation
- aws_service_discovery_private_dns_namespace, aws_service_discovery_service x2: model.llm-gateway-demo.local
- aws_secretsmanager_secret x2, random_password x2: litellm-master-key and model-api-key
- aws_iam_role x5, aws_iam_role_policy x4: task and execution roles, including Bedrock invoke access for the gateway
- aws_cloudwatch_metric_alarm x12, aws_cloudwatch_dashboard, aws_appautoscaling_* x4: monitoring and scaling

**Concerns**

| Severity | Area | Issue | Recommendation |
|---|---|---|---|
| medium | module.alb.aws_lb_listener.http, LITELLM_MASTER_KEY | The accepted finding CKV_AWS_2 shows the internet-facing ALB listens on HTTP only. The spec says clients must send LITELLM_MASTER_KEY, which is LiteLLM's admin key, to call the gateway. That key would therefore cross the internet unencrypted, even though only operator CIDRs can connect. | Add an HTTPS listener with an ACM certificate and redirect HTTP to it, or rotate the master key regularly and keep this dev-only as the spec states. |
| low | aws_security_group.services_2f2ddf0a88990c1af949f4a0170a05bc | Trivy AWS-0104 (accepted) reports a 'services' security group with unrestricted egress. The spec's isolation notes allow the services only 443 and, for the gateway, 8080 to the model. If this group is attached to the tasks, the model would gain unrestricted outbound access. | Check which resources use the 'services' security group. Make sure the gateway and model tasks use only their own restricted security groups. |

_Rationale:_ The plan only creates resources, matches the spec's architecture and has no unaccepted blocking findings. Because the admin key is sent over a plain-HTTP internet entry point, the listener should be reviewed before anyone relies on this deployment.

## Values to fill

None: no secret needs a hand-filled value.

Generated by Terraform (random, stored in the secret store; nothing to fill): `litellm-master-key`, `model-api-key`.

## Repo evidence

- `model.llm-gateway-demo.local:8080`: model is private and reached by the gateway at model.llm-gateway-demo.local:8080. LOCAL_API_BASE was rewritten from the compose value http:/…

## Not managed by Terraform

- Container images for gateway, model: built and pushed by infra-pilot's build step before the plan (passed in as var.images), not by Terraform.
- Terraform state bucket (S3, native lock file): created by infra-pilot before init, shared by all deployments; it is not in this plan and is not destroyed with it.
