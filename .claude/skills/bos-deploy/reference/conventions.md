# Conventions

## Names
- Environment `<env>`: lowercase, e.g. `dev`, `staging`. Root: `envs/<env>/`.
- Every resource name starts with `bos-<env>` (`local.name = "bos-${local.environment}"`). The pipeline's apply role
  is scoped to that prefix: a resource named differently fails at apply time with AccessDenied.
- SSM prefix: `/bos-<env>`. KMS alias: `alias/bos-<env>`. Log groups: `/bos/bos-<env>/...`.
- Never reuse the real servers' names or prefixes (`salesops-v15`, `salesops-dev`).

## Tags
Set once, in the root's provider `default_tags`; modules only add `Name` and purpose tags:

```hcl
default_tags {
  tags = {
    Project     = "bos-v1.5"
    Environment = local.environment
    Owner       = var.owner
    ManagedBy   = "terraform"
    Repository  = "devops-infra-bos-deploy/envs/${local.environment}"
  }
}
```
`CKV_BOS_1` fails a plan where any taggable resource lacks Project, Environment, Owner or ManagedBy.

## Provider and account
- `allowed_account_ids = [var.aws_account_id]` in every root. `aws_account_id` is set by `scripts/preflight.sh` from
  `SANDBOX_ACCOUNT_ID` in `.env` after it checks the live identity; never a committed file. No 12-digit number in
  any file (guard.py fails it).
- `region = var.region`, set in `terraform.tfvars` (`us-east-1`).

## Backend and state
- `backend "s3" {}` (partial). Values in `backend.hcl` (gitignored), from `backend.hcl.example`:
  bucket `bos-tfstate-<account>`, key `envs/<env>/terraform.tfstate`, `use_lockfile = true`, `encrypt = true`.
- The apply role can write only `envs/<env>/*` in the bucket.

## Secrets
- No secret is ever a variable, a tfvars value, an output or a local. The `secrets` module generates them
  (write-only, never in state) or creates `unset` placeholders.
- Personal or account details (emails, account IDs, ARNs from bootstrap) come from `.env` as `TF_VAR_*`.

## Variables and outputs
- Every variable has `type` and `description`; validate anything with a fixed format.
- Root variables (copy from dev): `aws_account_id`, `region`, `owner`, `availability_zone`, `alarm_emails`,
  `ingress_cidrs`, `ami_id`, `permissions_boundary_arn`, `github_repository`, `github_oidc_provider_arn`,
  `monthly_budget_usd`. Keep them: `scripts/offline-plan.sh` passes several of them.
- Outputs: the same set as dev (`instance_id`, `server_hostname`, `mission_control_url`, `ssm_session_command`,
  `ssm_prefix`, `parameter_names`, `alerts_topic_arn`, `deploy_role_arn`, `data_volume_id`, `app_document`).
  Never output a secret. `scripts/deploy.sh` and `scripts/app.sh` read `instance_id` and `app_document`.

## Versions
- Roots: `required_version = ">= 1.11.0"`, `aws ~> 6.0`, `random ~> 3.7`. Modules: `>= 6.0, < 7.0`.
- Module sources are relative paths (`../../modules/<name>`).
