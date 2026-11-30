# aws-ebs-snapshots

DLM snapshots of every volume tagged `Snapshot=<target_tag>`: daily (keep 7) and, for
prod-like environments, every 4 hours (keep 12), the schedule BOS prod runs today.

```hcl
module "snapshots" {
  source           = "../../../modules/aws-ebs-snapshots"
  name             = "bos-staging"
  target_tag       = module.host.snapshot_tag
  four_hourly_keep = 12
}
```
