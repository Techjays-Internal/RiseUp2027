# Deployment review: llm-gateway-demo (dev)

**Verdict: GO**

| | |
|---|---|
| Run | `20261212T163754Z` |
| Target | aws / serverless-container |
| Plan fingerprint | `dafa92e07abb738d` |

## Plan

```
Plan: 0 to create, 0 to update, 0 to replace, 76 to delete.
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
Destructive changes:
  module.alarms.aws_cloudwatch_metric_alarm.bedrock_spend[0] [delete]
  module.alarms.aws_cloudwatch_metric_alarm.metric["gateway-cpu"] [delete]
  module.alarms.aws_cloudwatch_metric_alarm.metric["gateway-healthy-hosts"] [delete]
  module.alarms.aws_cloudwatch_metric_alarm.metric["gateway-memory"] [delete]
  module.alarms.aws_cloudwatch_metric_alarm.metric["gateway-response-time-p95"] [delete]
  module.alarms.aws_cloudwatch_metric_alarm.metric["gateway-target-5xx"] [delete]
  module.alarms.aws_cloudwatch_metric_alarm.metric["model-cpu"] [delete]
  module.alarms.aws_cloudwatch_metric_alarm.metric["model-memory"] [delete]
  module.alarms.aws_cloudwatch_metric_alarm.min_running_tasks["gateway"] [delete]
  module.alarms.aws_cloudwatch_metric_alarm.min_running_tasks["model"] [delete]
  module.alarms.aws_cloudwatch_metric_alarm.running_tasks["gateway"] [delete]
  module.alarms.aws_cloudwatch_metric_alarm.running_tasks["model"] [delete]
  module.alb.aws_lb.this [delete]
  module.alb.aws_lb_listener.http [delete]
  module.alb.aws_lb_target_group.this [delete]
  module.alb.aws_security_group.this [delete]
  module.alb.aws_vpc_security_group_egress_rule.targets [delete]
  module.alb.aws_vpc_security_group_ingress_rule.listener["<operator-ip>/32"] [delete]
  module.dashboard.aws_cloudwatch_dashboard.this [delete]
  module.ecs_cluster.aws_ecs_cluster.this [delete]
  module.gateway.aws_appautoscaling_policy.this["cpu"] [delete]
  module.gateway.aws_appautoscaling_target.this[0] [delete]
  module.gateway.aws_cloudwatch_log_group.this [delete]
  module.gateway.aws_ecs_service.this [delete]
  module.gateway.aws_ecs_task_definition.this [delete]
  module.gateway.aws_iam_role.execution [delete]
  module.gateway.aws_iam_role.task [delete]
  module.gateway.aws_iam_role_policy.execution [delete]
  module.gateway.aws_iam_role_policy.task[0] [delete]
  module.gateway.aws_security_group.this[0] [delete]
  module.gateway.aws_service_discovery_service.this[0] [delete]
  module.gateway.aws_vpc_security_group_egress_rule.this[0] [delete]
  module.gateway.aws_vpc_security_group_egress_rule.this[1] [delete]
  module.gateway.aws_vpc_security_group_ingress_rule.service[0] [delete]
  module.kms.aws_kms_alias.this [delete]
  module.kms.aws_kms_key.this [delete]
  module.model.aws_appautoscaling_policy.upstream[0] [delete]
  module.model.aws_appautoscaling_target.this[0] [delete]
  module.model.aws_cloudwatch_log_group.this [delete]
  module.model.aws_ecs_service.this [delete]
  module.model.aws_ecs_task_definition.this [delete]
  module.model.aws_iam_role.execution [delete]
  module.model.aws_iam_role.task [delete]
  module.model.aws_iam_role_policy.execution [delete]
  module.model.aws_security_group.this[0] [delete]
  module.model.aws_service_discovery_service.this[0] [delete]
  module.model.aws_vpc_security_group_egress_rule.this[0] [delete]
  module.model.aws_vpc_security_group_ingress_rule.service[0] [delete]
  module.network.aws_cloudwatch_log_group.flow [delete]
  module.network.aws_default_security_group.default [delete]
  module.network.aws_eip.nat[0] [delete]
  module.network.aws_flow_log.this [delete]
  module.network.aws_iam_role.flow [delete]
  module.network.aws_iam_role_policy.flow [delete]
  module.network.aws_internet_gateway.this[0] [delete]
  module.network.aws_nat_gateway.this[0] [delete]
  module.network.aws_route_table.private[0] [delete]
  module.network.aws_route_table.public[0] [delete]
  module.network.aws_route_table_association.private[0] [delete]
  module.network.aws_route_table_association.private[1] [delete]
  module.network.aws_route_table_association.public[0] [delete]
  module.network.aws_route_table_association.public[1] [delete]
  module.network.aws_security_group.services [delete]
  module.network.aws_service_discovery_private_dns_namespace.this [delete]
  module.network.aws_subnet.private[0] [delete]
  module.network.aws_subnet.private[1] [delete]
  module.network.aws_subnet.public[0] [delete]
  module.network.aws_subnet.public[1] [delete]
  module.network.aws_vpc.this [delete]
  module.network.aws_vpc_endpoint.gateway["s3"] [delete]
  module.secrets.aws_secretsmanager_secret.this["litellm-master-key"] [delete]
  module.secrets.aws_secretsmanager_secret.this["model-api-key"] [delete]
  module.secrets.aws_secretsmanager_secret_version.this["litellm-master-key"] [delete]
  module.secrets.aws_secretsmanager_secret_version.this["model-api-key"] [delete]
  module.secrets.random_password.generated["litellm-master-key"] [delete]
  module.secrets.random_password.generated["model-api-key"] [delete]
```

## Automated controls

| Control | Result | Findings |
|---|---|---|

**Blocking: 0 · Accepted (risk register): 0 · Verified false positive: 0 · Advisory: 0**

## AI risk review

**Risk: low · Recommendation: approve**

This is a full teardown of the dev llm-gateway-demo deployment: 76 deletes and nothing created, updated or replaced. It removes the gateway and model ECS services and the internet-facing ALB. It also removes the VPC networking (NAT gateway, subnets, S3 endpoint, flow log), the Cloud Map namespace, the generated secrets, the KMS key, and the alarms and dashboard. Every resource belongs to this deployment's modules.

**Key changes**

- Delete ECS services, task definitions, autoscaling and log groups for gateway and model (module.gateway, module.model) and the ECS cluster
- Delete internet-facing ALB, listener, target group and its security group allowing the operator CIDR (module.alb)
- Delete VPC, subnets, NAT gateway, EIP, internet gateway, route tables, S3 gateway endpoint, flow log and private DNS namespace (module.network)
- Delete Secrets Manager secrets and generated passwords for litellm-master-key and model-api-key (module.secrets) and the KMS key/alias (module.kms)
- Delete 12 CloudWatch alarms and the dashboard (module.alarms, module.dashboard)

_Rationale:_ Every change is a delete within this dev deployment's own modules. The spec declares no datastores or buckets whose data must be kept, and the automated controls reported no findings, blocking or otherwise.

## Values to fill

None: no secret needs a hand-filled value.

Generated by Terraform (random, stored in the secret store; nothing to fill): `litellm-master-key`, `model-api-key`.

## Repo evidence

- `model.llm-gateway-demo.local:8080`: model is private and reached by the gateway at model.llm-gateway-demo.local:8080. LOCAL_API_BASE was rewritten from the compose value http:/…

## Not managed by Terraform

- Container images for gateway, model: built and pushed by infra-pilot's build step before the plan (passed in as var.images), not by Terraform.
- Terraform state bucket (S3, native lock file): created by infra-pilot before init, shared by all deployments; it is not in this plan and is not destroyed with it.
