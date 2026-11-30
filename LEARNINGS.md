# Learning log

What was studied, what came into BOS, what changed and why. Only sources actually read
are listed; the "still to study" list is honest about the rest.

## Week 1

### bos-v1.5 itself (studied 2026-12-02)

| File | What it taught | What the Terraform keeps |
|---|---|---|
| `docker-compose.yml`, `docker-compose.server.yml` | Services, health checks, migrations, volumes; the server file publishes Caddy alone, sets Memory to Google auth, and turns the Gmail reader on | 80/443 only; data on the root disk; the reader and auth-mode conditions in the staging review |
| `docs/DEV-SERVER.md` | Dev: t4g.small + 4 GB swap, SSM only, its own prefix, weekday hours, $25 budget, `local/server.env` | All of it, in `envs/bos/dev` |
| `docs/AWS-ACCESS.md` | Prod: DLM daily keep 7 + 4-hourly keep 12, status-check alarm through SNS, "at least 4 GB", "Elastic IP", "SSM instead of SSH" | `aws-ebs-snapshots`, `aws-host-alarms`, staging sizing |
| `deploy/aws/env-from-ssm.py` | The 14 required parameters, `unset` placeholder, `BRAIN_MODEL` as a plain parameter | `aws-ssm-secrets` generated/manual/plain split |
| `deploy/aws/iam/*.json` | OIDC roles trust one exact subject; may only `SendCommand` on one instance | `aws-github-deploy-role` (wildcards fail validation) |
| `deploy/aws/salesops-v15-alerts.py` | Disk alert at 85% | CloudWatch disk alarm at the same threshold |
| `scripts/init-env.sh` | Secrets are 24 random bytes as hex | Generated secrets: 48 random characters |

### Public repos (studied 2026-12-03; files fetched from their default branches)

#### terraform-aws-modules: `ec2-instance` (variables.tf, main.tf, outputs.tf), `vpc` (variables.tf), `security-group` (README)

| What they do | What we took | What we changed or kept, and why |
|---|---|---|
| Every variable typed and described; a `create` flag on each module | Already our rule (every variable has a description, CI checks it) | No `create` flag: our roots use `count` on the module call where something is optional (the deploy role) |
| ec2-instance outputs nearly everything (ids, ARNs, AZ, volumes, role, SG) | **Added** `security_group_id`, `role_arn`, `availability_zone`, `root_volume_id` to `aws-compose-host`: a snapshot restore needs the volume and its AZ | Kept the output list short otherwise; each output has a stated use |
| `ignore_ami_changes` is a variable, default false | | **Kept AMI and user_data changes always ignored.** The host holds Postgres; a new AMI must never replace it in a routine plan. Rebuilding is a deliberate act |
| vpc manages the default SG with no rules (`manage_default_security_group = true`) | Same: `aws_default_security_group` with no rules | |
| vpc flow logs off by default, traffic `ALL`, retention and KMS configurable | | **On by default, `REJECT` only, 30 days:** cheap evidence of who probes the host (lead accepted the KMS/retention findings) |
| security-group offers named rules ("https-443-tcp") | | We use explicit `aws_vpc_security_group_ingress_rule` resources, one per port, each with a description, so the plan review shows every opening |

#### Cloud Posse `terraform-null-label` (README, variables.tf)

| What they do | What we took | What we didn't |
|---|---|---|
| ids built from namespace, tenant, environment, stage, name, attributes; `id_length_limit` because AWS caps names | **Added** name validation to `aws-compose-host` (2-31 characters): the longest derived name, `<name>-host`, must fit IAM's 64 | Full label context: two names (`<app>-<env>`) plus `default_tags` cover our scale; the context object adds a concept every reader must learn |
| Labels become tags automatically | Same effect through the provider's `default_tags` (project, env, managed-by, program, repo) | |

#### Langfuse (`docker-compose.yml`)

| What they do | Lesson for BOS |
|---|---|
| Web and worker from the same release tag, worker starts after its dependencies are `service_healthy` | BOS does the same (`depends_on: condition: service_healthy` throughout) |
| Every internal service bound to 127.0.0.1; only the web port is meant to be reachable | **Confirms D18:** BOS's local mode on our hosts binds everything to 127.0.0.1 and we reach Mission Control through SSM. Verified from outside: every port closed |
| Secrets have insecure defaults marked `# CHANGEME` | The trap our generated, write-only SSM secrets avoid: there is no default to forget to change |

#### Dify (`docker/docker-compose.yaml`)

| What they do | Lesson for BOS |
|---|---|
| One image runs as `api`, `worker` or `beat` (`MODE`); only the api runs migrations (`MIGRATION_ENABLED`) | Exactly one migrator per database. BOS follows it: a one-off `memory-migrate` job, and SalesOps migrates before it serves; the reader and worker never migrate. Keep it that way in Week 3 runbooks |
| A one-off `init_permissions` job before the services | Same shape as `memory-migrate` (`restart: "no"`). One-off jobs must not use `restart: unless-stopped` (BOS's server file notes this too) |

#### checkov

Used as the gate: built-in AWS checks, plus our own in Python (a provider check) and YAML
(resource checks), with a self-test fixture that must fail.
