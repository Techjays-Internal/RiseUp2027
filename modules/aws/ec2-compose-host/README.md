# EC2 compose host (`aws/ec2-compose-host`)

One Graviton (arm64) EC2 host that runs an application's Docker Compose stack from a source bundle in S3, for apps that run on a single compose server today. No SSH: access, logs and redeploys go through SSM Session Manager.

## Usage

```hcl
module "host" {
  source                 = "../../modules/aws/ec2-compose-host"
  name                   = "bos-staging"
  vpc_id                 = module.network.vpc_id
  subnet_id              = module.network.public_subnet_ids[0]
  allowed_cidrs          = var.office_cidrs # never 0.0.0.0/0 unless allow_public = true
  ingress_ports          = [80]
  bundle_bucket          = module.bundles.bucket_name
  bundle_key             = "bos/releases/2026-12-11.tar.gz"
  compose_files          = ["docker-compose.yml", "docker-compose.prod.yml"]
  compose_profiles       = ["web"]
  post_up_commands       = ["docker compose exec -T web ./manage.py migrate --noinput"]
  kms_key_arn            = module.kms.key_arn
  eip_enabled            = true
  termination_protection = true # staging and production
  health_path            = "/health"
}
```

Put the application's environment in SSM Parameter Store under `/<name>/` (SecureString for secrets, encrypted with `kms_key_arn`); the last path segment becomes the variable name in `/opt/app/<compose_workdir>/.env`.

## What the bootstrap does (user data, first boot)

1. Starts the CloudWatch agent shipping `/var/log/app-bootstrap.log` to `/ec2-compose-host/<name>` (when `cloudwatch_logs_enabled`).
2. Adds a swap file (`swap_size_gb`, default 4 GiB).
3. Installs Docker, plus the Compose and Buildx plugins at pinned versions (`compose_version`, `buildx_version`), each verified against its release checksum.
4. Writes `/usr/local/sbin/app-deploy` and runs it: wait (up to 30 min) for `s3://<bundle_bucket>/<bundle_key>` (infra-pilot uploads it right after the apply that creates the bucket), download it, extract to `/opt/app`, pick the compose directory (`compose_workdir`, or the `.infra-pilot-compose-dir` marker infra-pilot writes at the bundle root when its root is a parent of the repository), build `<compose_workdir>/.env` (mode 600) from `aws ssm get-parameters-by-path --with-decryption`, run `pre_up_commands`, `docker compose -f ... --profile ... up -d --build`, then `post_up_commands`.

Operate over SSM (no SSH):

```sh
aws ssm start-session --target <instance_id>
sudo tail -n 200 /var/log/app-bootstrap.log   # bootstrap log (also in CloudWatch)
sudo app-deploy                               # redeploy: new bundle at the same key, or changed parameters
```

## Security defaults

- No key pair and no port 22 (`ingress_ports` rejects 22); Session Manager through `AmazonSSMManagedInstanceCore`.
- Ingress only on `ingress_ports` from `allowed_cidrs`; `0.0.0.0/0` is rejected unless `allow_public = true`.
- IMDSv2 only (hop limit 2 so containers can use the instance role), encrypted gp3 root volume (customer-managed key when set), EBS-optimized, detailed monitoring by default.
- Instance role: S3 `GetObject` on the bundle key's prefix only, SSM parameter reads on `/<name>` and `/<name>/*` only, `kms:Decrypt` on `kms_key_arn` only, CloudWatch agent policy.
- Optional termination protection (`termination_protection`; set true for staging and production).
- The AMI comes from the public SSM parameter (arm64 Amazon Linux 2023) and is ignored after creation, so a new AMI release never replaces a running host. `user_data_replace_on_change` is off for the same reason; redeploy with `app-deploy`.

## Dev schedule

`schedule_enabled = true` creates two EventBridge Scheduler schedules (start `cron(0 8 ? * MON-FRI *)`, stop `cron(0 19 ? * MON-FRI *)` in `schedule_timezone`) with a role that may only start and stop this instance (plus `kms:CreateGrant` for AWS resources when the volume uses a customer-managed key). The public IP changes on every start unless `eip_enabled`.

## Limitations

- One host, no load balancer or TLS: put an ALB or CloudFront in front for HTTPS, or terminate TLS in the compose stack.
- Egress is open (`0.0.0.0/0`) because the host builds images and downloads packages, base images and plugins. Restrict it with VPC endpoints and an egress proxy in production.
- The plugins come from GitHub releases, so the host needs internet access (public subnet with a public IP or EIP, or a NAT gateway).
- With `kms_key_arn` set, the key policy must allow the CloudWatch Logs service for the log group (as for every module that encrypts a log group).
- The bootstrap runs once; containers come back after a reboot through their compose `restart:` policies.

## Local emulator (Floci)

Not run on the emulator (EventBridge Scheduler and the SSM-resolved AMI are not emulated). Verified offline by `terraform test` with a mock provider (8 runs); the rendered bootstrap passes `bash -n`.

## Inputs

| Name | Type | Default | Description |
|---|---|---|---|
| `name` | `string` | required | Host name; also the SSM parameter path (/<name>/) the .env is built from. |
| `vpc_id` | `string` | required | VPC (module vpc-network output vpc_id). |
| `subnet_id` | `string` | required | Subnet for the host. A public subnet when eip_enabled or associate_public_ip is true. |
| `instance_type` | `string` | `"t4g.small"` | Graviton (arm64) instance type; the AMI is the arm64 Amazon Linux 2023 image. |
| `ami_ssm_parameter` | `string` | `"/aws/service/ami-amazon-linux-latest/al2023-ami-kernel-default-arm64"` | Public SSM parameter that resolves the AMI (arm64 Amazon Linux 2023 by default). |
| `root_volume_size` | `number` | `30` | Root volume size in GiB (encrypted gp3). Docker images and build cache live here. |
| `swap_size_gb` | `number` | `4` | Swap file size in GiB (0 disables swap). Builds on small instances need it. |
| `detailed_monitoring` | `bool` | `true` | Enable EC2 detailed (1-minute) monitoring. |
| `termination_protection` | `bool` | `false` | Enable API termination protection (set true for staging and production). |
| `eip_enabled` | `bool` | `false` | Attach an Elastic IP (stable public address). Requires a public subnet. |
| `associate_public_ip` | `bool` | `false` | Give the instance an ephemeral public IP (ignored for addressing when eip_enabled). |
| `ingress_ports` | `list(number)` | `[80]` | TCP ports opened to allowed_cidrs. Port 22 is rejected (access is through SSM Session Manager). |
| `allowed_cidrs` | `list(string)` | required | IPv4 CIDRs allowed to reach ingress_ports. 0.0.0.0/0 is rejected unless allow_public is true. |
| `allow_public` | `bool` | `false` | Allow 0.0.0.0/0 in allowed_cidrs (a deliberate, reviewed exception). |
| `bundle_bucket` | `string` | required | S3 bucket holding the application source bundle. |
| `bundle_key` | `string` | required | S3 key of the source bundle (tar.gz). The host may read every object under the key's prefix. |
| `compose_workdir` | `string` | `"."` | Directory of the compose project inside the bundle (relative to /opt/app), e.g. `bos-v1.5` when the bundle root is a parent of the repository. compose_files, the .env and pre/post commands are relative to it. |
| `compose_files` | `list(string)` | `["docker-compose.yml"]` | Compose files (relative to compose_workdir), passed as -f in order. |
| `compose_profiles` | `list(string)` | `[]` | Compose profiles to enable (--profile each). |
| `pre_up_commands` | `list(string)` | `[]` | Shell commands run in the compose directory before docker compose up (e.g. migrations prep). |
| `post_up_commands` | `list(string)` | `[]` | Shell commands run in the compose directory after docker compose up (e.g. seeding). |
| `compose_version` | `string` | `"2.32.4"` | Docker Compose plugin release (GitHub docker/compose), checksum-verified at install. |
| `buildx_version` | `string` | `"0.20.1"` | Docker Buildx plugin release (GitHub docker/buildx), checksum-verified at install. |
| `kms_key_arn` | `string` | `null` | Customer-managed KMS key: root volume, log group, SecureString parameters and the bundle (module kms-key output key_arn). |
| `cloudwatch_logs_enabled` | `bool` | `true` | Ship /var/log/app-bootstrap.log to a CloudWatch log group with the CloudWatch agent. |
| `log_retention_days` | `number` | `365` | Retention of the bootstrap log group. |
| `health_path` | `string` | `"/"` | Application health path, used in the url output. |
| `user_data_replace_on_change` | `bool` | `false` | Replace the instance when the bootstrap changes. Off by default: the host keeps its volumes; redeploy with `sudo app-deploy` over SSM. |
| `schedule_enabled` | `bool` | `false` | Stop and start the host on a weekday schedule with EventBridge Scheduler (dev cost saving). |
| `schedule_timezone` | `string` | `"UTC"` | IANA time zone of the schedule expressions. |
| `schedule_start_expression` | `string` | `"cron(0 8 ? * MON-FRI *)"` | Start expression (EventBridge Scheduler cron). |
| `schedule_stop_expression` | `string` | `"cron(0 19 ? * MON-FRI *)"` | Stop expression (EventBridge Scheduler cron). |
| `tags` | `map(string)` | `{}` | Tags applied to every resource. |

## Outputs

| Name | Description |
|---|---|
| `instance_id` | Instance ID (SSM Session Manager target; health check: instance state running). |
| `public_ip` | Elastic IP when eip_enabled, else the instance public IP (empty in a private subnet). |
| `private_ip` | Private IP address. |
| `security_group_id` | Host security group. |
| `role_name` | Instance role name, to attach further least-privilege policies. |
| `url` | Health URL: http://<public or private IP><health_path>. |
| `log_group_name` | CloudWatch log group of the bootstrap log (null when cloudwatch_logs_enabled is false). |

## Tests

`terraform test` in this directory runs offline plan tests with a mock AWS provider (no emulator or credentials): no ingress on port 22, IMDSv2 required, encrypted root volume, `0.0.0.0/0` rejected without `allow_public`, termination protection follows the variable, schedule resources only when enabled, the rendered compose command, and the IAM scoping.
