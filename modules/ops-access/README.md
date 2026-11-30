# ops-access

The role a GitHub workflow assumes through OIDC (no stored AWS keys) to deploy BOS onto one host. It is today's
`deploy/aws/iam/salesops-dev-github-ops-{policy,trust}.json` turned into a module:

| Today | This module |
|---|---|
| `ssm:SendCommand` on one instance + `AWS-RunShellScript` | Same, instance from an input |
| `ec2:StartInstances` on that instance | Same |
| Trust: `repo:...:ref:refs/heads/dev` | Trust: `repo:<owner/repo>:environment:<env>`, so the GitHub environment's required reviewers approve every run |
| Account `851725643801` and instance ID typed into JSON | From inputs; nothing hard-coded |

Today's dev role can also `ssm:PutParameter` two HubSpot parameters. That is left out on purpose: no HubSpot in the
bootcamp.

## Usage

```hcl
module "ops_access" {
  source = "../../modules/ops-access"
  count  = var.github_repository == null ? 0 : 1

  name               = "bos-dev"
  github_repository  = var.github_repository
  github_environment = "bos-dev-ops"
  oidc_provider_arn  = var.github_oidc_provider_arn
  instance_arn       = module.host.instance_arn
}
```

Outputs: `role_arn`.
