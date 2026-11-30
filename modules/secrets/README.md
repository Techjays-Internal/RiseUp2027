# secrets

The environment's settings and secrets in SSM Parameter Store, under one prefix, in the shape
`deploy/aws/env-from-ssm.py` reads (its `REQUIRED` list). This keeps today's model (secrets in Parameter Store, the
host's role reads only its own prefix) and adds one thing: **no secret value ever enters Terraform state, a plan file
or a `.tfvars` file.**

| Kind | How | Examples |
|---|---|---|
| Generated | `ephemeral "random_password"` written through `value_wo` (write-only, Terraform 1.11+) | DB passwords, `BRAIN_SERVER_TOKEN`, `CONNECTOR_TOKEN`, session secrets |
| Fernet | Same, shaped as a 32-byte URL-safe base64 key | `PERSON_TOKEN_ENCRYPTION_KEY` |
| Placeholder | Created as `unset` (the placeholder `env-from-ssm.py` understands), `ignore_changes = [value]` | `MEMORY_TOKEN` (seed mints it), Google OAuth (never set in the bootcamp) |
| Setting | Plain `String` | `BRAIN_MODEL = "fake"` |

Generated values are letters and digits only, because `docker-compose.yml` pastes them into
`postgresql://user:PASSWORD@host` URLs.

Rotate every generated secret by bumping `secret_version`. Validation refuses the real servers' prefixes
(`/salesops-v15`, `/salesops-dev`).

## Usage

```hcl
module "secrets" {
  source = "../../modules/secrets"

  parameter_prefix = "/bos-dev"
  account_id       = var.aws_account_id
  kms_key_arn      = module.kms.key_arn
}

# Give the host exactly this:
module "host" {
  # ...
  parameter_read_policy_json = module.secrets.read_policy_json
}
```

Outputs: `parameter_prefix`, `parameter_names`, `read_policy_json`.
