# SageMaker real-time endpoint (`aws/sagemaker-endpoint`)

SageMaker real-time inference endpoint: model, endpoint configuration with a KMS-encrypted ML volume, endpoint, a least-privilege execution role, an encrypted log group and optional autoscaling.

## Design

- **Container contract**: `model_image` serves `GET /ping` and `POST /invocations` on port 8080 (the SageMaker hosting contract). Weights are baked into the image or loaded from `model_data_url`.
- **Encryption**: `kms_key_arn` encrypts the instances' ML storage volume and the log group `/aws/sagemaker/Endpoints/<name>`.
- **Network**: `enable_network_isolation = true` (default) gives the container no outbound network access. Set `subnet_ids` and `security_group_ids` to place the model's network interfaces in private subnets.
- **Execution role**: the trust policy accepts only SageMaker acting for this account (`aws:SourceAccount`). The role may pull only the model's ECR repository (parsed from `model_image`), read only the `model_data_url` object, decrypt with `kms_key_arn`, write to the endpoint's log group and publish SageMaker metrics. EC2 network-interface actions are granted only when `subnet_ids` is set.
- **Updates**: models and endpoint configurations are immutable, so a change creates new ones (`create_before_destroy`). The endpoint then switches to them in place without downtime.
- **Autoscaling**: set `autoscaling_max_count` to turn on target tracking of `SageMakerVariantInvocationsPerInstance`. The default is a fixed `initial_instance_count` with no scaling resources.
- **Region**: comes from the provider (ADR "Modules take region and zones from the provider").

```hcl
module "finance_model" {
  source = "../../modules/aws/sagemaker-endpoint"

  name          = "finance-model"
  model_image   = "<account>.dkr.ecr.<region>.amazonaws.com/finance/model:v1"
  instance_type = "ml.m5.large"
  kms_key_arn   = module.kms.key_arn
  tags          = local.tags

  autoscaling_max_count = 2
}
```

Callers need `sagemaker:InvokeEndpoint` on `endpoint_arn`. For an ECS service, pass it in `task_policy_statements`.

## Inputs

| Name | Type | Default | Description |
|---|---|---|---|
| `name` | `string` | required | Endpoint name (also the prefix of the model, endpoint configuration, role and log group). |
| `model_image` | `string` | required | Inference container image implementing the SageMaker hosting contract (serves GET /ping and POST /invocations on port 8080). An ECR image in the account is pulled with a role scoped to that repository. |
| `model_data_url` | `string` | `null` | Optional S3 URL of the model artefact (s3://bucket/key.tar.gz), unpacked into /opt/ml/model. Null when the weights are baked into the image. |
| `environment` | `map(string)` | `{}` | Plain, NON-SECRET environment variables of the inference container. |
| `instance_type` | `string` | `"ml.m5.large"` | Instance type of the production variant (e.g. ml.m5.large; ml.g5.xlarge for GPU). |
| `initial_instance_count` | `number` | `1` | Instances of the production variant at creation (and the autoscaling minimum when autoscaling_min_count is null). |
| `kms_key_arn` | `string` | `null` | KMS key that encrypts the ML storage volume of the instances and the log group (module kms-key output key_arn). Set it in every non-test environment. Instance types with only NVMe instance storage (e.g. ml.m5d.*, ml.g4dn.*) reject a volume key: use null for those. |
| `enable_network_isolation` | `bool` | `true` | Block all outbound network access from the inference container (SageMaker still downloads model_data_url for it). Turn off only for containers that must call other services. |
| `subnet_ids` | `list(string)` | `[]` | Private subnets to run the model in (module vpc-network output subnet_ids). Empty = SageMaker-managed network. |
| `security_group_ids` | `list(string)` | `[]` | Security groups of the model's network interfaces; required when subnet_ids is set. |
| `container_startup_health_check_timeout_in_seconds` | `number` | `600` | Seconds SageMaker waits for GET /ping to succeed after the container starts (60-3600); raise it for large models. |
| `log_retention_days` | `number` | `365` | Retention of the endpoint log group /aws/sagemaker/Endpoints/<name>. |
| `tags` | `map(string)` | `{}` | Tags applied to every resource. |
| `autoscaling_max_count` | `number` | `null` | Maximum instance count. Setting it turns on target tracking on invocations per instance; null (default) = no autoscaling. |
| `autoscaling_min_count` | `number` | `null` | Minimum instance count when autoscaling is on (null = initial_instance_count). |
| `autoscaling_invocations_per_instance` | `number` | `100` | Target invocations per instance per minute (SageMakerVariantInvocationsPerInstance) for the target-tracking policy. Measure the model's throughput and set about half of it. |
| `autoscaling_scale_in_cooldown` | `number` | `300` | Seconds after a scale-in before another scale-in. |
| `autoscaling_scale_out_cooldown` | `number` | `60` | Seconds after a scale-out before another scale-out. |

## Outputs

| Name | Description |
|---|---|
| `endpoint_name` | Endpoint name (InvokeEndpoint EndpointName). |
| `endpoint_arn` | Endpoint ARN, for a caller's sagemaker:InvokeEndpoint permission (e.g. ecs-service task_policy_statements). |
| `invoke_url` | SageMaker runtime URL of the endpoint (POST, SigV4-signed). |
| `model_name` | Name of the current SageMaker model. |
| `role_arn` | Execution role SageMaker uses to pull the image and artefact and write logs. |
| `log_group` | Log group of the endpoint's containers. |
| `autoscaling_enabled` | Whether Application Auto Scaling manages the instance count (autoscaling_max_count set). |

## Tests

`tests/sagemaker-endpoint.tftest.hcl` plans the module offline with mock providers (`terraform test`, no emulator, credentials or charges). It covers secure defaults, role scoping, VPC placement, autoscaling and input validation. `tests/fixtures/echo-model` is a minimal container that implements the hosting contract, for manual tests against a real account or an emulator.
