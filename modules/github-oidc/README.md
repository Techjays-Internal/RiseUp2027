# github-oidc

How the pipeline signs in to AWS: GitHub OIDC, no stored keys (the pattern today's `server-ops` and `dev-ops`
workflows already use). Applied once from `bootstrap/` by an administrator of the sandbox account, never by the
pipeline itself.

| Role | Trusted from | Can do | Why scoped this way |
|---|---|---|---|
| `bos-tf-plan` | `repo:<owner/repo>:ref:refs/heads/main` | `ReadOnlyAccess`, read state and take the lock, decrypt BOS SecureStrings through SSM | A plan must refresh every resource; it never writes anything but the lock file |
| `bos-<env>-tf-apply` | `repo:<owner/repo>:environment:bos-<env>` only | Manage resources named `bos-<env>-*`, parameters under `/bos-<env>/`, keys tagged `Environment=<env>`, EC2 in the sandbox region | The GitHub environment's required reviewers are the approval gate: no approval, no token. One role per environment, so a dev approval can never touch staging |
| `bos-workload-boundary` | n/a (a permissions boundary) | Upper bound on every role the apply role creates; denies all IAM | The apply role can create roles, so without a boundary it could create an admin role for itself |

Honest limits, written down rather than hidden:
- `ec2:*` is pinned to the sandbox region, not to tagged resources. EC2's create calls don't all support tag
  conditions, and a half-working tag policy would fail mid-apply.
- `dlm:*` has no resource-level permissions for create.
- The plan role can decrypt BOS SecureStrings (through SSM only), because refreshing a SecureString reads it.

## Usage

```hcl
module "github_oidc" {
  source = "../modules/github-oidc"

  account_id        = var.aws_account_id
  github_repository = "your-org/bos-v1.5-bootcamp"
  environments      = ["dev", "staging"]
  state_bucket_name = module.state.bucket_name
}
```

Outputs: `oidc_provider_arn`, `plan_role_arn`, `apply_role_arns`, `permissions_boundary_arn`.
