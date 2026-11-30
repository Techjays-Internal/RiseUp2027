# registry

One private ECR repository per BOS image for one environment: `<name>/memory`, `<name>/brain`, `<name>/salesops` and
`<name>/mission-control` (D63). The repositories are configured as follows:
- **Tags:** immutable, and each one is a release id.
- **Scanning:** every image is scanned on push.
- **Encryption:** the environment's KMS key.
- **Retention:** the newest 5 images are kept, so you can roll back without a rebuild.
- **Teardown:** `force_delete` removes the images along with the environment.

```hcl
module "registry" {
  source = "../../modules/registry"

  name        = local.name        # bos-<env>
  kms_key_arn = module.kms.key_arn
}

# host: pull only
additional_policies = { pull-images = module.registry.pull_policy_json }
```

Outputs:
- `registry` (for `docker login`)
- `repository_prefix`, `images`, `repository_arns`
- `pull_policy_json` (for the host), `push_policy_json` (for `image-build`)
