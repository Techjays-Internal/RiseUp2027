# Module catalog

Each module has a README with a usage block. Wire them in this order (outputs feed inputs):

```
kms ──► network (flow log key) ──► security (vpc_id)
   ├──► storage (volume key) ─────────────┐
   ├──► artifacts (bundle key) ──► compute.additional_policies, app-deploy.artifacts_bucket
   │       └──► image-build (artifacts_bucket, read_releases_policy_json)
   ├──► registry (image key) ──► image-build (registry, repository_prefix, images, push_policy_json)
   │                        └──► compute.additional_policies (pull_policy_json), app-deploy (registry, repository_prefix, images)
   ├──► secrets ──► compute (parameter_read_policy_json, ssm_prefix, security_group_ids, data_volume_id)
   │                   └──► monitoring, scheduler, ops-access (instance_id / instance_arn)
   └──► monitoring (topic key), scheduler (schedule key)
secrets ──► app-deploy (ssm_prefix; other_env_prefixes = every other envs/ folder, computed with fileset: copy dev's)
compute.snapshot_tag_value == storage.snapshot_tag_value == backup.snapshot_tag_value
  (same string, or nothing is snapshotted: CKV_BOS_4 checks the root disk, CKV_BOS_6 every EBS volume)
storage.availability_zone == the host subnet's AZ (EBS attaches only within its AZ)
```

| Module | Required inputs | Inputs environments usually set |
|---|---|---|
| `kms` | `name`, `account_id` | `deletion_window_in_days` |
| `network` | `name`, `availability_zones` | `cidr_block`, `kms_key_arn`, `flow_log_retention_days`, `permissions_boundary_arn` |
| `security` | `name`, `vpc_id` | `ingress_cidrs`, `enable_http3` |
| `storage` | `name`, `availability_zone`, `kms_key_arn`, `snapshot_tag_value` | `size_gb`, `final_snapshot` |
| `artifacts` | `bucket_name` (`bos-<env>-artifacts-<account>`), `kms_key_arn`, `region` | `release_retention_days` |
| `secrets` | `parameter_prefix`, `account_id`, `kms_key_arn` | `settings` (`BRAIN_MODEL`) |
| `compute` | `name`, `bos_env`, `ssm_prefix`, `vpc_id`, `subnet_id`, `security_group_ids`, `parameter_read_policy_json`, `snapshot_tag_value` | `attach_data_volume`, `data_volume_id`, `additional_policies`, `instance_type`, `swap_size_gb`, `root_volume_size_gb`, `kms_key_arn`, `ami_id`, `termination_protection`, `detailed_monitoring`, `permissions_boundary_arn`, `sandbox_compose_overlay` |
| `backup` | `name`, `snapshot_tag_value` | `daily_retain_count`, `enable_frequent`, `permissions_boundary_arn` |
| `monitoring` | `name`, `environment`, `instance_id`, `kms_key_arn` | `alarm_emails`, `auto_recover`, `monthly_budget_usd` |
| `scheduler` | `name`, `instance_id`, `instance_arn` | `kms_key_arn`, `start_cron`, `stop_cron`, `permissions_boundary_arn` |
| `registry` | `name`, `kms_key_arn` | `images`, `keep_images` |
| `image-build` | `name`, `account_id`, `region`, `kms_key_arn`, `artifacts_bucket`, `read_releases_policy_json`, `registry`, `repository_prefix`, `images`, `push_policy_json` | `compute_type`, `permissions_boundary_arn` |
| `app-deploy` | `name`, `ssm_prefix`, `region` | `other_env_prefixes`, `expect_data_volume`, `artifacts_bucket`, `registry`, `repository_prefix`, `images`, `build_parallelism`, `timeout_seconds` |
| `ops-access` | `name`, `github_repository`, `github_environment`, `oidc_provider_arn`, `instance_arn` | `permissions_boundary_arn`; use `count = var.github_repository == null ? 0 : 1` |
| `github-oidc` | bootstrap only, never in an environment root | |
| `state-backend` | bootstrap only (bucket and key have `prevent_destroy`) | |

Pass `permissions_boundary_arn = var.permissions_boundary_arn` to every module that creates a role (network, compute,
backup, scheduler, ops-access): the pipeline's apply role can only create roles that carry it.

The sandbox Compose overlay: `sandbox_compose_overlay = file("${path.module}/../../compose/docker-compose.sandbox.yml")`.
