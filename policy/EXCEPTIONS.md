# Policy exceptions

checkov findings we chose to accept, with the reason. **Each row needs the lead's
approval** before a skip is added to the code; until then the finding stays red in
`policy/run.sh`. Rejected rows get fixed instead.

| Date | Check | Resource | Why it fails | Proposed reason to accept | Status |
|---|---|---|---|---|---|
| 2026-12-02 | CKV_AWS_126 | `aws-compose-host` `aws_instance.this` (dev) | No detailed monitoring | Per-environment choice: dev off for cost, staging sets `detailed_monitoring = true` | **accepted** by the lead, 2026-12-02 |
| 2026-12-02 | CKV_AWS_158 | `aws-network` flow log group | Not encrypted with a customer KMS key | Holds rejected-connection metadata only; a CMK adds cost and key management | **accepted** by the lead, 2026-12-02 |
| 2026-12-02 | CKV_AWS_338 | `aws-network` flow log group | Kept 30 days, not 1 year | Enough to see who probes a sandbox host; 1 year is a production retention rule | **accepted** by the lead, 2026-12-02 |
| 2026-12-02 | CKV_AWS_297 | `aws-instance-schedule` start and stop schedules | No customer KMS key | The payload is an instance ID | **accepted** by the lead, 2026-12-02 |
| 2026-12-02 | CKV_AWS_358 | `aws-github-deploy-role` trust policy | checkov can't evaluate a variable subject | The variable's validation refuses wildcards and requires an exact `repo:` subject | **accepted** by the lead, 2026-12-02 |
| 2026-12-02 | CKV2_AWS_34 | `aws-ssm-secrets` plain parameters | String, not SecureString | Only non-secret settings (`BRAIN_MODEL`); BOS stores them as plain String too | **accepted** by the lead, 2026-12-02 |
| 2026-12-02 | CKV_AWS_18 | `bootstrap-aws` state bucket | No S3 access logging | Needs a second log bucket; CloudTrail data events are the better audit if needed | **accepted** by the lead, 2026-12-02 |
| 2026-12-02 | CKV_AWS_144 | `bootstrap-aws` state bucket | No cross-region replication | Doubles storage for sandbox state that versioning (90 days) already protects | **accepted** by the lead, 2026-12-02 |
| 2026-12-02 | CKV2_AWS_62 | `bootstrap-aws` state bucket | No event notifications | Nothing consumes state-bucket events | **accepted** by the lead, 2026-12-02 |
| 2026-12-03 | CKV_AWS_18, CKV_AWS_144, CKV2_AWS_62 | `bootstrap-aws` artifacts bucket (release bundles) | Same three as the state bucket | Same reasoning as the state bucket; bundles also expire after 30 days and can be rebuilt from source | **accepted** by the lead, 2026-12-03 (first applied by Claude from the state-bucket decision, then confirmed) |

## Fixed instead of excepted

| Date | Check | What it found | Fix |
|---|---|---|---|
| 2026-12-02 | CKV_AWS_394 | The subnet used "the first available AZ"; if AWS's list changed, the next plan would **replace the subnet and the host on it** | `aws-network` now requires an explicit `availability_zone`; dev pins `us-east-1a` |
