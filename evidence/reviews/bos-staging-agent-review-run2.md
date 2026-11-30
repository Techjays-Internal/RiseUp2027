# bos-staging: infrastructure review
**Platform:** AWS Compose Host (BOS runs today as a Compose stack on a single EC2 host behind Caddy, per `docs/DEV-SERVER.md:9`).
**Verdict:** GO WITH CONDITIONS

## What gets created
| module or resource | purpose | cost note |
|---|---|---|
| `aws-network` | A VPC with one public subnet | |
| `aws-compose-host` | One t4g.medium EC2 host running Docker Compose behind Caddy | check current pricing |
| `aws-ssm-secrets` | Parameter Store settings under `/bos-staging` | |
| `aws-ebs-snapshots` | DLM snapshots of the root disk | |
| `aws-host-alarms` | CloudWatch alarms for host status, disk, and memory | |
| `aws-budget` | Monthly cost budget | |
| `aws-github-deploy-role` | GitHub Actions OIDC role for deployments | |

## How this environment differs from dev
| setting | reference (dev) | this env (staging) | why |
|---|---|---|---|
| `bos_env` | `dev` | `prod` | BOS's scripts know dev and prod only. |
| `instance_type` | `t4g.small` | `t4g.medium` | `docs/AWS-ACCESS.md:10` requires at least 4 GB RAM for v1.5. |
| `stopped_on_schedule` | `true` | `false` | Staging is always on. |
| `four_hourly_keep` | `0` | `12` | Prod's DLM policy requires 4-hourly snapshots. |
| `termination_protection` | `false` | `true` | Prod-shaped environments are protected. |
| `detailed_monitoring` | `false` | `true` | Prod-shaped environments have detailed monitoring. |
| `budget` | `$25` | `$50` | Assumed higher budget for larger instance and always-on schedule. |
| `prefix` | `/bos-dev` | `/bos-staging` | Separate SSM prefix. |
| `cidr` | `10.40.0.0/16` | `10.41.0.0/16` | Different /16 so the two never overlap. |
| `allow_start` | `true` | `false` | Always-on environments don't need start permissions. |

## Wired automatically
- Network, host, and security groups.
- Generated secrets (`POSTGRES_PASSWORD`, `MEMORY_DB_PASSWORD`, `SALESOPS_DB_PASSWORD`, `BRAIN_DB_PASSWORD`, `BRAIN_SERVER_TOKEN`, `CONNECTOR_TOKEN`, `SALESOPS_SESSION_SECRET`, `BOSM_SESSION_SECRET`).
- Plain settings (`BRAIN_MODEL = "fake"`).

## Values a person must fill
- `PERSON_TOKEN_ENCRYPTION_KEY`: `aws ssm put-parameter --name /bos-staging/PERSON_TOKEN_ENCRYPTION_KEY --type SecureString --overwrite --value ...`
- `GOOGLE_OAUTH_CLIENT_ID`: `aws ssm put-parameter --name /bos-staging/GOOGLE_OAUTH_CLIENT_ID --type SecureString --overwrite --value ...`
- `GOOGLE_OAUTH_CLIENT_SECRET`: `aws ssm put-parameter --name /bos-staging/GOOGLE_OAUTH_CLIENT_SECRET --type SecureString --overwrite --value ...`
- `MEMORY_TOKEN`: `aws ssm put-parameter --name /bos-staging/MEMORY_TOKEN --type SecureString --overwrite --value ...`
- `MEMORY_OPS_TOKEN`: `aws ssm put-parameter --name /bos-staging/MEMORY_OPS_TOKEN --type SecureString --overwrite --value ...`

## Repo rules
- **Sandbox account only:** Enforced by Terraform provider `allowed_account_ids` (`BOOTCAMP.md:10`).
- **Keep the Gmail reader and worker off:** Condition on the deploy. A staging override must keep `salesops-reader` and `salesops-worker` off, as `docker-compose.server.yml` turns the reader on (`BOOTCAMP.md:12`).
- **No Google sign-in, HubSpot, Google Chat or production model credentials:** Condition on the person filling the manual parameters (`BOOTCAMP.md:12`).
- **Use the fake model and the demo rep:** Enforced by `BRAIN_MODEL = "fake"` in Terraform (`BOOTCAMP.md:12`).

## Not managed by Terraform
1. Deploying BOS onto the host (`deploy/aws/salesops-v15-deploy.sh`).
2. Filling the manual parameters.
3. Activating the `env` cost allocation tag once in Billing.
4. Confirming the SNS email subscription.
5. BOS's on-host alert timer and build-cache prune timer (installed by its deploy).
6. Disabling termination protection before teardown (requires an approved change setting `termination_protection = false`).

## Left at code default
None.

## Skipped
None.

## Checks
- **Validate:** Passed.
- **Policy:** Passed.
- **Plan:** Did not run. Missing `config.aws.env` and `AWS_PROFILE`.

## Assumptions and open questions
- **Budget:** Assumed $50/month for staging.
- **Network:** Assumed `10.41.0.0/16` CIDR to avoid overlap with dev.
- **Sign-in:** `docker-compose.server.yml` sets Memory to `BOSM_AUTH_MODE: google` and turns SalesOps' dev sign-in header off. With Google sign-in excluded by the bootcamp, nobody can sign in to a server-shaped environment. How will users sign in?
