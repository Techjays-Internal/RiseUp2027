# bos-staging: infrastructure review
**Platform:** AWS EC2 host with Docker Compose (BOS v1.5 runs as a Compose stack on a single server today, `BOOTCAMP.md:20`).
**Verdict:** GO WITH CONDITIONS

## What gets created
| module or resource | purpose | cost note |
|---|---|---|
| `aws-network` | VPC and public subnet for the host | |
| `aws-ssm-secrets` | Parameter Store for settings and secrets | |
| `aws-compose-host` | EC2 instance running Docker Compose | `t4g.medium` |
| `aws-ebs-snapshots` | DLM lifecycle policy for root disk snapshots | |
| `aws-host-alarms` | CloudWatch alarms for host health | |
| `aws-budget` | AWS Budget for cost tracking | $50/month |
| `aws-github-deploy-role` | GitHub Actions OIDC role for deployments | |

## How this environment differs from dev
| setting | reference | this env | why |
|---|---|---|---|
| `bos_env` | `dev` | `prod` | Staging is shaped like production (`platforms/aws-compose-host.md:40`). |
| Instance | `t4g.small` | `t4g.medium` | Production needs at least 4 GB RAM (`docs/AWS-ACCESS.md:10`). |
| Hours | weekdays 09:00 to 21:00 IST | always on | Staging is always on (`platforms/aws-compose-host.md:40`). |
| Snapshots | daily keep 7 | daily keep 7, 4-hourly keep 12 | Prod's DLM policy (`platforms/aws-compose-host.md:40`). |
| Protection | none | termination protection, detailed monitoring | Prod-like environment (`platforms/aws-compose-host.md:40`). |
| Alarms | `stopped_on_schedule = true` | `stopped_on_schedule = false` | Staging is always on (`platforms/aws-compose-host.md:40`). |
| Budget | $25 | $50 | Assumed for staging. |
| Prefix | `/bos-dev` | `/bos-staging` | Separate environment prefix. |
| Network CIDR | `10.40.0.0/16` | `10.41.0.0/16` | So the two never overlap (`platforms/aws-compose-host.md:40`). |

## Wired automatically
- `POSTGRES_PASSWORD`
- `MEMORY_DB_PASSWORD`
- `SALESOPS_DB_PASSWORD`
- `BRAIN_DB_PASSWORD`
- `BRAIN_SERVER_TOKEN`
- `CONNECTOR_TOKEN`
- `SALESOPS_SESSION_SECRET`
- `BOSM_SESSION_SECRET`

## Values a person must fill
- `PERSON_TOKEN_ENCRYPTION_KEY`: `aws ssm put-parameter --name /bos-staging/PERSON_TOKEN_ENCRYPTION_KEY --type SecureString --value <value>`
- `GOOGLE_OAUTH_CLIENT_ID`: `aws ssm put-parameter --name /bos-staging/GOOGLE_OAUTH_CLIENT_ID --type SecureString --value <value>`
- `GOOGLE_OAUTH_CLIENT_SECRET`: `aws ssm put-parameter --name /bos-staging/GOOGLE_OAUTH_CLIENT_SECRET --type SecureString --value <value>`
- `MEMORY_TOKEN`: `aws ssm put-parameter --name /bos-staging/MEMORY_TOKEN --type SecureString --value <value>`
- `MEMORY_OPS_TOKEN`: `aws ssm put-parameter --name /bos-staging/MEMORY_OPS_TOKEN --type SecureString --value <value>`

## Repo rules
- **Sandbox account only:** Enforced by Terraform provider `allowed_account_ids` (`BOOTCAMP.md:10`).
- **No real mail or CRM:** Enforced by using the fake model (`BRAIN_MODEL = "fake"`) and leaving Google sign-in unset (`BOOTCAMP.md:12`).
- **Never print a secret:** Condition on the person (`README.md:233`).
- **Read-only first:** Condition on the person (`docs/AWS-ACCESS.md:15`).

## Not managed by Terraform
- Deploying BOS onto the host: `deploy/aws/salesops-v15-deploy.sh`
- Filling manual parameters: `aws ssm put-parameter ...`
- Activating the `env` cost allocation tag: Billing console
- Confirming the SNS email subscription: Email inbox

## Left at code default
- `BRAIN_COMMAND`: `engines-demo` (`docker-compose.yml:86`)
- `BOSM_AUTH_MODE`: `dev` (`docker-compose.yml:66`)

## Skipped
- `GOOGLE_GENAI_USE_VERTEXAI`: Not used with the fake model.

## Checks
- **Validate:** Passed.
- **Policy:** Passed. Warnings for `CKV_AWS_358`, `CKV_AWS_338`, `CKV_AWS_158`, `CKV2_AWS_34` are listed in `policy/EXCEPTIONS.md` awaiting the lead's decision.
- **Plan:** Did not run. Missing `config.aws.env` and `AWS_PROFILE` set to the sandbox profile.

## Assumptions and open questions
- Staging budget is assumed to be $50/month.
- Staging instance type is `t4g.medium` to provide at least 4 GB RAM.
- Staging network CIDR is `10.41.0.0/16`.
