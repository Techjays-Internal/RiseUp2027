# Conventions

## Names and tags

- Name every resource `<app>-<env>` or `<app>-<env>-<thing>`, lowercase with hyphens.
- AWS: the provider sets `default_tags` with `project = "<app>"`, `env = "<env>"`,
  `managed-by = "terraform"`, `program = "rise-up-2027"`, `repo = "riseup-infra"`.
  The budget module filters cost by the `env` tag, so it must be right.

## Providers and versions

Root modules pin providers exactly; library modules give a minimum.

| Provider | Version |
|---|---|
| hashicorp/aws | 6.74.0 |
| hashicorp/random | 3.7.2 |
| hashicorp/google | 7.46.2 |
| vercel/vercel | 5.29.0 |
| supabase/supabase | 1.11.1 |

Credentials always come from the environment (an AWS profile, gcloud ADC,
VERCEL_API_TOKEN, SUPABASE_ACCESS_TOKEN), never from variables.

## Backends

- AWS roots: `backend "s3" {}`. `scripts/aws/tf.sh` passes bucket, key
  (`<app>/<env>/terraform.tfstate`), region, `use_lockfile = true` and `encrypt = true`.
- GCP, Vercel and Supabase roots: `backend "gcs" {}`; `scripts/plan.sh` passes the rest.

## The account guard (AWS)

Every AWS root declares `variable "aws_account_id"` with the validation used in
`envs/bos/dev/variables.tf`, and the provider sets
`allowed_account_ids = [var.aws_account_id]`. `TF_VAR_aws_account_id` comes from
`config.aws.env`. Never hard-code an account ID.

## Variables and outputs

Every variable and output has a description. Secret-looking variables are
`sensitive = true`. Emails, CIDRs and IDs that identify people or accounts come from
variables (set in config files outside git), never from code.

## Secrets

- AWS: the `aws-ssm-secrets` module under the environment's own prefix `/<app>-<env>`.
  Generated values are write-only (never in state); values a person or script fills are
  `manual`, created as `unset`.
- GCP-side apps: `data "google_secret_manager_secret_version"` with secret ID
  `<app>-<env>-<kebab-name>`, each listed in `secrets.txt`.
