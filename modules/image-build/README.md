# image-build

An on-demand AWS CodeBuild project on arm64 that builds one release bundle's BOS images into the environment's
registry (D64). It isn't a CI/CD pipeline: there's no source repository, webhook, trigger or schedule.
`scripts/app.sh` starts it with `RELEASE=<release id>`, after a person has approved the release.

A build does the following, in order:
1. Checks the bundle's SHA-256 sums.
2. Runs BOS's own `docker compose build`, with a sandbox host's build values (analytics off).
3. Pushes `<prefix>/<image>:<release>` for each image that's missing.

Images already in the registry are skipped.

```hcl
module "image_build" {
  source = "../../modules/image-build"

  name                      = local.name
  account_id                = var.aws_account_id
  region                    = var.region
  kms_key_arn               = module.kms.key_arn
  artifacts_bucket          = module.artifacts.bucket_name
  read_releases_policy_json = module.artifacts.read_policy_json
  registry                  = module.registry.registry
  repository_prefix         = module.registry.repository_prefix
  images                    = module.registry.images
  push_policy_json          = module.registry.push_policy_json
  permissions_boundary_arn  = var.permissions_boundary_arn
}
```

The build role can do exactly three things:
- read `releases/*`
- push to this environment's repositories
- write its own log group

It has no SSM access. The build runs in privileged mode, which is how CodeBuild runs Docker.

Cost: arm1.small costs $0.0034 per build-minute. A BOS release takes roughly 15 to 25 minutes to build.
