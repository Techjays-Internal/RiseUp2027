# state-backend

An S3 bucket for Terraform state: versioned, KMS-encrypted, public access blocked, TLS only, old versions expired after
90 days. Locking uses Terraform's S3 lock file (`use_lockfile = true`, Terraform 1.10+), so there is no DynamoDB table.

Each environment keeps its state at `envs/<env>/terraform.tfstate`, which is also what the per-environment apply role
is scoped to (see `github-oidc`).

## Usage

```hcl
module "state" {
  source      = "../modules/state-backend"
  bucket_name = "bos-tfstate-${var.aws_account_id}"
}
```

Then, in each environment's `backend.hcl` (gitignored; copy `backend.hcl.example`):

```hcl
bucket       = "bos-tfstate-<account-id>"
key          = "envs/dev/terraform.tfstate"
region       = "us-east-1"
use_lockfile = true
encrypt      = true
```

Outputs: `bucket_name`, `bucket_arn`, `kms_key_arn`.
