# artifacts

A private bucket for the BOS application's release bundles. `scripts/release.py` uploads source snapshots to
`releases/<release id>/`, and the host downloads them through `modules/app-deploy` and builds the images on itself
(DECISIONS.md D58).

```hcl
module "artifacts" {
  source      = "../../modules/artifacts"
  bucket_name = "bos-dev-artifacts-${var.aws_account_id}"
  kms_key_arn = module.kms.key_arn
  region      = var.region
}
# and on the host: additional_policies = { artifacts = module.artifacts.read_policy_json }
```

- **Hardened:** KMS with the environment's key, versioning, all public access blocked, TLS-only bucket policy, and
  owner-enforced object ownership.
- **Disposable:** `force_destroy = true`, so teardown removes it with its bundles. Releases expire after 30 days.
- **Least privilege:** `read_policy_json` lets the host read `releases/*` and decrypt only through S3. The host can't
  write, delete or list anything else.

Outputs: `bucket_name`, `bucket_arn`, `read_policy_json`.
