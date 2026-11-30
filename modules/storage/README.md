# storage

An encrypted gp3 data volume for `/var/lib/docker` on the BOS host: images, build cache and the Postgres volume.
Week 1 kept Postgres on the root disk, so replacing the host replaced the database. Now the host can be rebuilt and
the volume re-attached.

```hcl
module "storage" {
  source             = "../../modules/storage"
  name               = "bos-dev"
  availability_zone  = "us-east-1a" # same AZ as the host subnet
  size_gb            = 30
  kms_key_arn        = module.kms.key_arn
  snapshot_tag_value = "bos-dev"     # the backup module snapshots it
}
```

The compute module attaches it (`data_volume_id`) and mounts it before Docker starts. The volume is found by its EBS
serial number, never by device name, because Nitro instances rename devices.

| Input | Default | Notes |
|---|---|---|
| `size_gb` | 30 | 10-1024 |
| `iops` / `throughput_mbps` | 3000 / 125 | the free gp3 baseline |
| `kms_key_arn` | required | always encrypted |
| `final_snapshot` | `true` | teardown leaves a snapshot behind (a cost; set false in throwaway sandboxes) |

Policy: CKV_BOS_6 fails any EBS volume without a `Snapshot` tag; checkov's CKV_AWS_3/189 fail it unencrypted.
