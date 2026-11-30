# Platform: a Docker Compose stack on one AWS host (BOS)

Use this when the app runs today as a Compose stack on a single server (BOS v1.5:
`docker-compose.yml` plus `docker-compose.server.yml` on an EC2 host behind Caddy).

## The spec is the Compose files

Read both files with `read_compose`. The local file is the stack; the server file says
what changes on a server. From them, take: which services run (profiles are off unless
the server file turns them on), what is published (on BOS servers only Caddy, 80 and
443), health checks, one-off migration jobs, named volumes (they live on the host's
root disk, so snapshots protect them), and every setting that comes from a secret.

## What the server file switches on (bos-staging run 1 missed both)

A production-shaped environment runs `docker-compose.server.yml` on top. For BOS it:
- turns the **Gmail reader on** (`salesops-reader: profiles: !reset []`). The fake model
  does not stop mail being read. BOOTCAMP.md keeps the reader and worker off, so for any
  bootcamp environment this is a condition on the deploy (a staging override that keeps
  `salesops-reader` off), never "enforced by the fake model";
- sets Memory to `BOSM_AUTH_MODE: google` and turns SalesOps' dev sign-in header off.
  With Google sign-in excluded by the bootcamp, nobody can sign in to a server-shaped
  environment. Say so as an open question; don't call the auth mode a "code default".

Read both files with `read_compose` before writing the profile (`write_profile` refuses
otherwise), and cite their lines, not this skill file (the review gate refuses citations
of skill files).

## Map the stack onto the library

| The app needs | Module |
|---|---|
| A network with one public subnet | `aws-network` (pin `availability_zone`) |
| The host: Docker, Compose, swap, SSM-only, 80/443 only, Elastic IP | `aws-compose-host` |
| Every secret and setting the server reads from Parameter Store | `aws-ssm-secrets` |
| Snapshots of the root disk (Postgres and volumes live there) | `aws-ebs-snapshots` |
| Alarms when the host, disk or memory fails | `aws-host-alarms` |
| Office-hours start and stop (dev only) | `aws-instance-schedule` |
| A cost budget | `aws-budget` |
| GitHub Actions deploys without stored keys | `aws-github-deploy-role` (only when a subject is given) |

## Secrets for BOS

`deploy/aws/env-from-ssm.py` lists what the server reads (its `REQUIRED` tuple):
- generated (random, like `scripts/init-env.sh`): the four database passwords,
  BRAIN_SERVER_TOKEN, CONNECTOR_TOKEN, SALESOPS_SESSION_SECRET, BOSM_SESSION_SECRET;
- manual: PERSON_TOKEN_ENCRYPTION_KEY (a Fernet key), GOOGLE_OAUTH_CLIENT_ID and
  GOOGLE_OAUTH_CLIENT_SECRET (left unset in the bootcamp), MEMORY_TOKEN and
  MEMORY_OPS_TOKEN (minted by `scripts/seed.sh`);
- plain: BRAIN_MODEL = "fake" (the bootcamp never uses a real model key).

## Dev and staging

| | dev (like today's dev server) | staging (shaped like production) |
|---|---|---|
| bos_env | dev | prod (BOS's scripts know dev and prod only) |
| Instance | t4g.small, 4 GB swap | at least 4 GB RAM (docs/AWS-ACCESS.md: "Give v1.5 at least 4 GB") |
| Hours | weekdays 09:00 to 21:00 IST | always on: no schedule |
| Snapshots | daily, keep 7 | daily keep 7 and every 4 hours keep 12 (prod's DLM policy) |
| Protection | none | termination protection and detailed monitoring on |
| Alarms | stopped_on_schedule = true | stopped_on_schedule = false |
| Budget | $25 (today's dev budget) | your choice, stated in the review as an assumption |
| Prefix | /bos-dev | /bos-staging |
| Network CIDR | 10.40.0.0/16 | a different /16, so the two never overlap |

## Filling parameters and tearing down

- The secrets module creates every manual parameter as `unset`, so the command a person
  runs is `aws ssm put-parameter --name /<app>-<env>/<NAME> --type SecureString --overwrite --value …`.
  Without `--overwrite` it fails.
- With `termination_protection = true`, a teardown first needs an approved change that
  sets it to false; say so in the review of any protected environment.
- A deploy role for an always-on environment gets `allow_start = false`.

## Not managed by Terraform (say so in the review)

Deploying BOS onto the host: the service images or the four source repos, then BOS's
own deploy (`deploy/aws/salesops-v15-deploy.sh` reads `local/server.env`, which the host
module writes). Filling the manual parameters. Activating the `env` cost allocation tag
once in Billing. Confirming the SNS email subscription. BOS's on-host alert timer and
build-cache prune timer (installed by its deploy).

## BOS's own rules that bind every environment (BOOTCAMP.md)

Sandbox account only; never BOS's account or the `bos` profile; never its parameter
prefixes or instances; Gmail reader and worker stay off; no Google sign-in, HubSpot,
Chat or production model credentials; synthetic data only.
