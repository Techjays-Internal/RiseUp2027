# What BOS needs from infrastructure

Source of truth: `docker-compose.yml` (local) and `docker-compose.server.yml` (server), `docs/DEV-SERVER.md`,
`docs/AWS-ACCESS.md`, `deploy/aws/`. Summarised here so you don't have to re-derive it.

## The stack (one host, Docker Compose)

| Service | Image | Port (in container) | Health check | Data | Published on server |
|---|---|---|---|---|---|
| postgres | pgvector/pgvector:pg16 | 5432 | `pg_isready` over TCP | volume `pgdata`, `baseline` | no |
| memory-migrate | memory image | – | one-off `alembic upgrade head`, restart "no" | – | no |
| memory | memory image | 8000 | `/healthz` | – | no |
| brain | brain image (linux/arm64) | 8000 | `/health` | volume `brain-data` | no |
| fake-model | brain image | 8080 | `/health` | – | no (profile `fake-model`) |
| salesops-api | salesops image | 8090 | TCP connect (after migrations) | – | no |
| mission-control (Caddy) | built locally | 80, 443, 443/udp | `/index.html` | volumes `caddy-data`, `caddy-config` | **yes: the only one** |
| salesops-worker / salesops-reader | salesops image | – | – | – | off in the bootcamp |
| logs (Dozzle) + log-socket | pinned images | – | dozzle healthcheck | – | through Caddy, `/logs/` |

Migrations: Memory has a one-off migrate job the API waits for (`service_completed_successfully`); SalesOps
migrates in its own start command before uvicorn listens, so "healthy" means "migrated".

So the infrastructure needs: **one host** (arm64, 4 GB RAM or 2 GB + swap), **a disk** that holds the Docker
volumes (Postgres lives there, not in RDS), **80/443 open and nothing else**, **an Elastic IP** (Caddy's certificate
is for `<ip-with-dashes>.sslip.io`), **secrets in SSM** under one prefix, **a role** that reads only that prefix.

## What today's hand-built hosting does (and the module that keeps it)

| Today | Module |
|---|---|
| EC2 per environment, SSM only, no SSH | `compute` |
| Only 80/443 open (Caddy) | `security` |
| Elastic IP, sslip.io hostname | `compute` |
| `local/server.env`: `BOS_ENV`, `BOS_SSM_PREFIX`, `SERVER_HOSTNAME` | `compute` (user data) |
| Postgres and Docker data on disk, snapshotted | `storage` (separate data volume, new here) + `backup` |
| `salesops-v15-deploy.sh` run on the host | `app-deploy` (SSM document: preflight, then hand-off) |
| Secrets in Parameter Store under `/salesops-dev/` or `/salesops-v15/`, host role reads only its own | `secrets` (+ `kms`) |
| DLM snapshots: daily 21:30 UTC keep 7; every 4 h keep 12 (prod) | `backup` |
| CloudWatch `StatusCheckFailed` alarm → SNS email | `monitoring` |
| Budget `salesops-dev-monthly`, $25 | `monitoring` |
| EventBridge Scheduler start 09:00 / stop 21:00 IST weekdays (dev) | `scheduler` |
| GitHub workflow → OIDC role → `ssm:SendCommand` on that one host | `ops-access` |
| In-host alerts (mail not read, Brain stuck, disk, certificate, preflight) | not Terraform: `deploy/aws/salesops-v15-alerts.py`, installed by the deploy |

## Constraints that come from BOS code, not from taste

- **Region us-east-1**: `deploy/aws/env-from-ssm.py` hard-codes `REGION = "us-east-1"`.
- **`BOS_ENV` is `dev` or `prod` only**: the deploy script and env-from-ssm.py refuse anything else. Staging uses
  `prod` with its own prefix and hostname.
- **Required parameters** (env-from-ssm.py `REQUIRED`): four DB passwords, `BRAIN_SERVER_TOKEN`, `CONNECTOR_TOKEN`,
  `SALESOPS_SESSION_SECRET`, `BOSM_SESSION_SECRET`, `PERSON_TOKEN_ENCRYPTION_KEY` (Fernet), Google OAuth ID/secret,
  `MEMORY_TOKEN`, `MEMORY_OPS_TOKEN`, `BRAIN_MODEL`. The `secrets` module creates all of them.
- **Passwords go into Postgres URLs**, so generated values are letters and digits only.
- **The server overlay turns the Gmail reader on.** The `compute` module writes `docker-compose.sandbox.yml` to keep it
  off (see `compose/README.md` for the remaining gap).

## Where BOS lives

The BOS repository is **not** copied into this project. Read it where it is: `$BOS_REPO_DIR` from `.env`
(default `..`: this project sits inside the bos-v1.5 repo folder). Start with `BOOTCAMP.md`, `docs/HANDOFF.md` section 4,
`docker-compose.yml`, `docker-compose.server.yml`, `docs/DEV-SERVER.md` and `deploy/aws/`. Never copy its contents
into a file that could be published.
