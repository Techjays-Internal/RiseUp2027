# Deployment review: llm-gateway-demo (dev)

**Verdict: NO-GO: 1 blocking finding; AI review recommends do not approve**

| | |
|---|---|
| Run | `20261212T155122Z` |
| Target | aws / serverless-container |
| Plan fingerprint | `d786312c4a8016f0` |

## Plan

```
Plan: 4 to create, 8 to update, 7 to replace, 10 to delete.
Resources by type:
  aws_appautoscaling_policy                     1
  aws_cloudfront_cache_policy                   1
  aws_cloudfront_distribution                   1
  aws_cloudfront_response_headers_policy        1
  aws_cloudwatch_dashboard                      1
  aws_cloudwatch_metric_alarm                   4
  aws_ecs_service                               2
  aws_ecs_task_definition                       2
  aws_iam_role_policy                           1
  aws_lb                                        1
  aws_lb_listener                               1
  aws_lb_target_group                           1
  aws_security_group                            3
  aws_vpc_endpoint                              1
  aws_vpc_security_group_egress_rule            4
  aws_vpc_security_group_ingress_rule           4
Destructive changes:
  module.alb.aws_lb.this [delete create]
  module.alb.aws_lb_listener.http [delete create]
  module.alb.aws_lb_target_group.this [delete create]
  module.alb.aws_security_group.this [delete create]
  module.alb.aws_vpc_security_group_egress_rule.targets [delete create]
  module.alb.aws_vpc_security_group_ingress_rule.listener["<operator-ip>/32"] [delete]
  module.gateway.aws_ecs_task_definition.this [delete create]
  module.gateway.aws_iam_role_policy.task[0] [delete]
  module.gateway.aws_security_group.this[0] [delete]
  module.gateway.aws_vpc_security_group_egress_rule.this[0] [delete]
  module.gateway.aws_vpc_security_group_egress_rule.this[1] [delete]
  module.gateway.aws_vpc_security_group_ingress_rule.service[0] [delete]
  module.model.aws_ecs_task_definition.this [delete create]
  module.model.aws_security_group.this[0] [delete]
  module.model.aws_vpc_security_group_egress_rule.this[0] [delete]
  module.model.aws_vpc_security_group_ingress_rule.service[0] [delete]
  module.network.aws_vpc_endpoint.gateway["s3"] [delete]
```

## Automated controls

| Control | Result | Findings |
|---|---|---|
| app-secrets | passed | 0 |
| checkov | findings | 10 |
| conftest | passed | 0 |
| environment | skipped | 0 |
| gitleaks | passed | 0 |
| infracost | skipped | 0 |
| tflint | findings | 1 |
| trivy | findings | 5 |

**Blocking: 1 · Accepted (risk register): 13 · Verified false positive: 0 · Advisory: 2**

### Blocking findings

- **checkov CKV_AWS_305** module.gateway_cdn.aws_cloudfront_distribution.this: Ensure CloudFront distribution has a default root object configured

## AI risk review

**Risk: medium · Recommendation: do not approve**

This plan updates the dev llm-gateway-demo deployment, which has a public 'gateway' (port 4000) and an internal 'model' (port 8080), both on ECS Fargate. It replaces the ALB, its listener, target group and security group. It removes the ALB ingress rule that limited access to the operator IP. It merges the per-service security groups and deletes the gateway task role policy and the S3 VPC gateway endpoint. It also adds a CloudFront distribution with cache and response-headers policies in front of the gateway. One checkov finding on that CloudFront distribution is blocking and not accepted.

**Key changes**

- Replace module.alb.aws_lb.this, module.alb.aws_lb_listener.http, module.alb.aws_lb_target_group.this and module.alb.aws_security_group.this (the ALB gets a new DNS name)
- Delete module.alb.aws_vpc_security_group_ingress_rule.listener["<operator-ip>/32"], the operator-IP restriction on the ALB
- New CloudFront entry point: aws_cloudfront_distribution, aws_cloudfront_cache_policy, aws_cloudfront_response_headers_policy (module.gateway_cdn)
- Replace module.gateway.aws_ecs_task_definition.this and module.model.aws_ecs_task_definition.this; update both aws_ecs_service
- Delete the per-service security groups and their rules for gateway and model; trivy shows a shared aws_security_group.services in their place
- Delete module.gateway.aws_iam_role_policy.task[0] and module.network.aws_vpc_endpoint.gateway["s3"]

**Concerns**

| Severity | Area | Issue | Recommendation |
|---|---|---|---|
| high | CKV_AWS_305, module.gateway_cdn.aws_cloudfront_distribution.this | Blocking checkov finding with no risk acceptance: the CloudFront distribution has no default root object configured. | Set default_root_object on the distribution, or add CKV_AWS_305 to the risk-acceptance register, since the gateway is an API and may not need a root object. Then re-run the controls. |
| medium | module.alb.aws_vpc_security_group_ingress_rule.listener["<operator-ip>/32"], operator_cidrs, aws_lb | The only ALB ingress rule, which limited access to the operator IP, is deleted. tflint reports that variable "operator_cidrs" is declared but not used. The accepted finding AWS-0053 says the load balancer is exposed to the internet. Together these suggest the operator allowlist was dropped by mistake, which opens the gateway to everyone. | Confirm that dropping the allowlist is intended. If it is not, wire var.operator_cidrs back into the ALB (or CloudFront) ingress rules. |
| medium | aws_cloudfront_distribution, module.gateway_cdn.aws_cloudfront_distribution.this | The spec names the ALB as the gateway's only public entry and does not call for a CDN. The plan adds a CloudFront distribution, a second internet-facing entry point, with no WAF and no logging (both accepted). | Confirm that CloudFront is wanted. If it is, add it to the spec and make sure the ALB accepts traffic only from CloudFront. If it is not, remove module.gateway_cdn. |
| low | module.network.aws_vpc_endpoint.gateway["s3"] | The S3 gateway VPC endpoint is deleted. If the Fargate tasks run in private subnets without NAT, ECR image layer pulls (served from S3) may fail. | Check that tasks still have a route to S3/ECR (a NAT gateway or the remaining endpoint) before applying. |
| low | module.gateway.aws_iam_role_policy.task[0] | The gateway task role inline policy is deleted. If the gateway needed it at runtime, the redeployed task may lose permissions. | Confirm the gateway does not need those permissions, or that the single remaining aws_iam_role_policy covers them. |

_Rationale:_ The blocking checkov finding CKV_AWS_305 on the CloudFront distribution is not accepted, so this plan can't be applied. Separately, removing the operator-IP ingress rule together with the unused operator_cidrs variable and the new CloudFront entry point, which the spec doesn't call for, should be confirmed before re-planning.

## Values to fill

None: no secret needs a hand-filled value.

Generated by Terraform (random, stored in the secret store; nothing to fill): `litellm-master-key`, `model-api-key`.

## Repo evidence

- `model.llm-gateway-demo.local:8080`: 'gateway' is the only public entry, behind the ALB. 'model' is internal only and reached at http://model.llm-gateway-demo.local:8080/v1. Thi…

## Not managed by Terraform

- Container images for gateway, model: built and pushed by infra-pilot's build step before the plan (passed in as var.images), not by Terraform.
- Terraform state bucket (S3, native lock file): created by infra-pilot before init, shared by all deployments; it is not in this plan and is not destroyed with it.

## Assumptions

- Sizing: 'model' looks like a local LLM inference server and gets cpu 1024 / memory 4096, an assumption. CPU inference on Fargate ARM64 is slow, and a larger model may need up to 8192 MB, or GPU/EC2, which Fargate cannot provide. 'gateway' gets cpu 512 / memory 1024.
- Secrets: LITELLM_MASTER_KEY comes from the generated secret 'litellm-master-key'. LOCAL_API_KEY (gateway) and LLAMA_API_KEY (model) share the generated secret 'model-api-key', on the assumption that the gateway sends this key to authenticate to the model server.
- Not configured: HOSTED_API_KEY, HOSTED_API_BASE and HOSTED_MODEL, an optional hosted/third-party LLM provider. Without them the gateway is assumed to use only the local model. Add them as secret/env if a hosted fallback is wanted.
