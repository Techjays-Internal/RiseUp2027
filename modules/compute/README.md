# compute

The BOS host: one EC2 instance that runs the Docker Compose stack, built the way today's hand-built servers are
(BOS `docs/DEV-SERVER.md`, `docs/AWS-ACCESS.md`). Adapted from Week 1's `host` module: the security group moved to
`modules/security`, and the Docker data can live on a separate volume from `modules/storage`, attached here and
mounted at `/var/lib/docker` before Docker starts.

| Today (by hand) | This module |
|---|---|
| SSM only, no SSH, only 80 and 443 open | No key pair; `security_group_ids` from `modules/security` (80, 443, 443/udp only) |
| Postgres on the host's disk | `attach_data_volume` + `data_volume_id`: attached at `/dev/sdf`, found by EBS serial, formatted once, mounted at `/var/lib/docker`; `stop_instance_before_detaching` |
| Elastic IP, `<ip-with-dashes>.sslip.io` | `aws_eip` allocated first, so user data can name its own hostname |
| Role reads only its prefix (`salesops-dev-host-role` reads `/salesops-dev/`) | Inline policy = the secrets module's `read_policy_json`, plus `AmazonSSMManagedInstanceCore` |
| `local/server.env` with `BOS_ENV`, `BOS_SSM_PREFIX`, `SERVER_HOSTNAME` | Written by user data, mode 600, owned by `bos` |
| t4g.small + 4 GB swap (dev); "give v1.5 at least 4 GB" | `instance_type`, `swap_size_gb` |
| DLM snapshots of the root disk | `Snapshot` tag on the instance and root volume, targeted by the backup module |

Safe defaults: IMDSv2 required, metadata hop limit 1 (containers cannot borrow the host role), encrypted gp3 root,
termination protection on, detailed monitoring on.

The AMI is read as "current Ubuntu 24.04" at create time and then ignored (`ignore_changes = [ami, user_data]`), so a
new Ubuntu release never plans a replacement of the host and its Postgres volume. Rebuild deliberately with
`-replace=module.host.aws_instance.host`.

Not in scope: deploying BOS itself. `modules/app-deploy` checks the host and hands off to BOS's
`deploy/aws/salesops-v15-deploy.sh`, which needs the four service repos.

## Usage

```hcl
module "compute" {
  source = "../../modules/compute"

  name                       = "bos-dev"
  bos_env                    = "dev"
  ssm_prefix                 = module.secrets.parameter_prefix
  vpc_id                     = module.network.vpc_id
  subnet_id                  = module.network.public_subnet_ids[0]
  security_group_ids         = [module.security.security_group_id]
  attach_data_volume         = true
  data_volume_id             = module.storage.volume_id
  instance_type              = "t4g.small"
  swap_size_gb               = 4
  parameter_read_policy_json = module.secrets.read_policy_json
  snapshot_tag_value         = "bos-dev"
  termination_protection     = false # sandbox: must tear down in one step
}
```

Outputs: `instance_id`, `instance_arn`, `public_ip`, `hostname`, `mission_control_url`, `role_name`,
`ssm_session_command`, `data_mount`.
