# Plan review: llm-gateway-demo, hardened run 2 (8 December 2026)

This is the deployment the Week 2 benchmark, canary and rollback drill ran on (run `20261208T121050Z`,
71 resources). Run 1 (60 resources, before hardening) is reviewed in
[llm-gateway-demo-2026-12-08.md](llm-gateway-demo-2026-12-08.md). Approval record:
[docs/approvals/llm-gateway-demo/20261208T121050Z.json](../approvals/llm-gateway-demo/20261208T121050Z.json).

## Engineer's review notes (what changed after run 1, and why)

| Area | Run 1 (AI draft / first deploy) | Run 2 (reviewed and changed) | Verified in the plan |
|---|---|---|---|
| Public entry | ALB listener open to `0.0.0.0/0` (accepted for one run only) | **Rejected**: `allowed_cidrs = var.operator_cidrs`, supplied at deploy time, never committed; the variable rejects `0.0.0.0/0` | 1 listener ingress rule for `<operator-ip>/32` |
| Model service | Shared security group with the gateway, internet egress, no API key | **Corrected**: own security group admitting only the gateway SG on 8080; egress 443 only; `LLAMA_API_KEY` from a generated secret; non-root, read-only root | 4 security groups, 3 ingress / 4 egress rules, 2 secrets |
| Gateway | Master key only; no limits; message logging on; Swagger UI at `/` | **Corrected**: per-model rpm/tpm and parallel limits, `max_tokens` cap hook, message logging off, docs UI off, health path `/health/liveliness` | gateway task definition and target group health check |
| Bedrock access | Drafted with a hosted API key | **Rejected**: task role on exactly three model ARNs (`bedrock:InvokeModel*`), enforced by policy IP-016 | 1 `aws_iam_role_policy` for the gateway task |
| Network egress | NAT for everything | **Added** an S3 gateway endpoint (free) for image layers | 1 `aws_vpc_endpoint` |
| Observability | 11 alarms, dashboard (with the run-1 `flatten()` fix) | Kept; dashboard cost panel formula corrected after the run (period-aware, per 1,000 requests) | 11 `aws_cloudwatch_metric_alarm`, 1 `aws_cloudwatch_dashboard` |

**Gates:** 0 blocking, 15 accepted by register entries scoped to dev (and, for the ALB, to this app only:
CKV_AWS_260 is *not* accepted, so the CIDR restriction is enforced). **AI review:** low risk, approve with
caution. **Outcome:** applied (delegated approval, written authorisation in the record), 4/4 healthy;
verified live: no key → 401, `/docs` → 404, ALB allows only the operator /32, model reachable only from
the gateway SG, `max_tokens` 4000 capped (476 tokens returned). Destroyed the same day (71/71).

## Agent output (review summary, unedited except redaction)

# Deployment review: llm-gateway-demo (dev)

| | |
|---|---|
| Run | `20261208T121050Z` |
| Target | aws / serverless-container |
| Plan fingerprint | `97951e4d056ab85e` |

## Plan

```
Plan: 71 to create, 0 to update, 0 to replace, 0 to delete.
Resources by type:
  aws_cloudwatch_dashboard                      1
  aws_cloudwatch_log_group                      3
  aws_cloudwatch_metric_alarm                   11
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

**Blocking: 0 · Accepted (risk register): 15 · Advisory: 0**

## AI risk review

**Risk: low · Recommendation: approve with caution**

This plan creates a new dev deployment of llm-gateway-demo on ECS Fargate, with no updates, replacements or deletions. It adds two services: a public LiteLLM gateway behind an internet-facing ALB and a private model service reached through Cloud Map at model.llm-gateway-demo.local. It also creates a VPC with a NAT gateway, an S3 gateway endpoint and flow logs, two generated secrets, IAM roles, and monitoring (log groups, 11 alarms, a dashboard). All findings are accepted, and no control errored.

**Key changes**

- aws_ecs_cluster, aws_ecs_service (2), aws_ecs_task_definition (2): the gateway and model services
- aws_lb, aws_lb_listener, aws_lb_target_group: internet-facing entry point for the gateway, as the spec requires
- aws_security_group (4), aws_vpc_security_group_ingress_rule (3), aws_vpc_security_group_egress_rule (4): separate security groups for the ALB, gateway and model
- aws_service_discovery_private_dns_namespace, aws_service_discovery_service (2): private DNS name for the model service
- aws_vpc, aws_subnet (4), aws_nat_gateway, aws_eip, aws_internet_gateway, aws_vpc_endpoint, aws_flow_log: network layer
- aws_secretsmanager_secret (2), random_password (2): litellm-master-key and model-api-key
- aws_iam_role (5), aws_iam_role_policy (4): execution and task roles, including Bedrock access for the gateway
- aws_cloudwatch_metric_alarm (11), aws_cloudwatch_dashboard, aws_cloudwatch_log_group (3): monitoring
- aws_kms_key, aws_kms_alias

**Concerns**

| Severity | Area | Issue | Recommendation |
|---|---|---|---|
| low | aws_security_group.services_2f2ddf0a88990c1af949f4a0170a05bc | The plan has 4 security groups but the spec calls for only three (ALB, gateway, model). The fourth is a shared 'services' group that trivy AWS-0104 reports as allowing unrestricted egress. The finding is accepted, but if this group is attached to the gateway or model tasks, it cancels the spec's isolation rule: gateway egress limited to 443 and 8080 to the model, model egress limited to 443. | Check that the 'services' security group is not attached to the gateway or model ECS services. Each service should use only its own restricted group. |
| low | aws_kms_key, aws_kms_alias | The plan creates a KMS key and alias that the spec doesn't mention. The accepted findings show that neither the secrets nor the log groups use a customer-managed key, so the key's purpose isn't clear from the input. | Confirm what the key is for (for example, a module default). Remove it if nothing uses it, to avoid the monthly KMS key charge. |
| low | module.alb.aws_lb_listener.http, LITELLM_MASTER_KEY | The ALB listener is HTTP only (accepted finding CKV_AWS_2). The spec says clients must send LITELLM_MASTER_KEY, which is LiteLLM's admin key, so that key crosses the internet unencrypted. The operator CIDR allow-list only partly offsets this. | Keep this deployment dev/demo only, as the spec says, and supply narrow TF_VAR_operator_cidrs. Add an HTTPS listener before any wider use. |

_Rationale:_ This is a create-only dev deployment with no blocking findings, and its resources largely match the spec. The extra 'services' security group with open egress and the unexplained KMS key are worth checking before you apply.
