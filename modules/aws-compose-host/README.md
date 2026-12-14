# aws-compose-host

One EC2 host that runs a Docker Compose stack behind Caddy: BOS's hosting model today
(docs/DEV-SERVER.md, docs/AWS-ACCESS.md), in code.

| Kept from today's hand-built host | How |
|---|---|
| SSM only, no SSH | `AmazonSSMManagedInstanceCore`, no key pair, no port 22 |
| Only 80 and 443 open | security group with 80/tcp, 443/tcp, 443/udp |
| Elastic IP, sslip.io hostname | `aws_eip`; `hostname` output |
| Reads only its own settings prefix | inline policy on `ssm_prefix` + `kms:Decrypt` via SSM only |
| Headroom (a 2 GB host froze once) | swap file; `instance_type` validated as Graviton |
| `local/server.env` (BOS_ENV, prefix, hostname) | written at first boot |
| Disk alarm data | CloudWatch agent publishes `disk_used_percent` and `mem_used_percent` |

Safe defaults: IMDSv2 only with hop limit 1 (containers can't read the host's
credentials), encrypted gp3 root disk, a new AMI or boot script never replaces the host
(`ignore_changes`), and the validation refuses BOS's real SSM prefixes.

```hcl
module "host" {
  source        = "../../../modules/aws-compose-host"
  name          = "bos-dev"
  bos_env       = "dev"
  ssm_prefix    = "/bos-dev"
  vpc_id        = module.network.vpc_id
  subnet_id     = module.network.public_subnet_id
  instance_type = "t4g.small"
}
```

Release bundles: with `artifact_bucket_arn`, the host may read objects under `<name>/`
in that bucket and nothing else (`scripts/aws/bos-release.sh` puts them there).

Not managed here: deploying BOS onto the host (BOS's own deploy script does that).
