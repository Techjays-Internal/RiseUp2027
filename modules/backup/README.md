# backup

DLM snapshots of every volume tagged `Snapshot = <snapshot_tag_value>` (the host module tags its root disk, which holds
the Postgres volume). Defaults mirror today's prod policy in `docs/AWS-ACCESS.md`: daily at 21:30 UTC, keep 7. Set
`enable_frequent = true` for the extra every-4-hours schedule prod runs (keep 12, tag `Purpose=4h`).

Snapshots outlive the policy. Tearing an environment down leaves its snapshots behind on purpose; delete them by hand
when you are sure (filter on the `SnapshotPolicy` tag).

## Usage

```hcl
module "backup" {
  source = "../../modules/backup"

  name               = "bos-staging"
  snapshot_tag_value = "bos-staging"
  enable_frequent    = true # production-shaped
}
```

Outputs: `policy_id`, `policy_arn`.
