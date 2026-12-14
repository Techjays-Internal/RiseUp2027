# BOS v1.5: the stack the Terraform must host

Mapped on 2026-12-02 from `bos-v1.5` (commit `25a2b73`): `docker-compose.yml` (local) and
`docker-compose.server.yml` (layered on top on a server). Extracted with the agent's
`read_compose` tool, then checked by hand.

## Services

| Service | Image or build | Local ports | Server ports | Health check | Runs on a server? |
|---|---|---|---|---|---|
| postgres | `pgvector/pgvector:pg16` | 127.0.0.1:5540 | none | `pg_isready` over TCP | yes |
| memory-migrate | build `bos-memory-v1.5` | none | none | one-off job (`alembic upgrade head`), `restart: "no"` | yes, then exits |
| memory | same image | 127.0.0.1:5541 | none | `GET /healthz` | yes, `BOSM_AUTH_MODE` dev → **google** |
| brain | build `bos-brain-v1.5/engines` (**linux/arm64**) | 127.0.0.1:5542 | none | `GET /health` | yes |
| fake-model | the Brain's image | none | none | `GET /health` | profile `fake-model` |
| salesops-api | build `BOS-SalesOps/src` | 127.0.0.1:5543 | none | TCP 8090 (after its migrations) | yes |
| mission-control | Caddy + the React page | 127.0.0.1:5544 | **80, 443, 443/udp** | `GET /mc/` | yes: the only published service |
| salesops-worker | SalesOps image | none | none | none | **off** (profile `worker`, not reset) |
| salesops-reader | SalesOps image | none | none | none | **on** (`profiles: !reset []`) |
| logs | `amir20/dozzle:v11.3.1` | (server only) | via Caddy `/logs/` | `/dozzle healthcheck` | yes |
| log-socket | `tecnativa/docker-socket-proxy:v0.4.2` | (server only) | none, internal network | none | yes |

## What that means for the infrastructure

| BOS needs | Why (source) | Provided by |
|---|---|---|
| One arm64 host with Docker Compose ≥ 2.24 | Brain image is linux/arm64; `!reset` and `!override` need 2.24 (README) | `aws-compose-host` (Graviton, Compose pinned) |
| At least 4 GB RAM | "Give v1.5 at least 4 GB, or add swap" (`docs/AWS-ACCESS.md:35`) | staging t4g.medium; dev t4g.small + 4 GB swap |
| Only 80 and 443 reachable | server file publishes Caddy alone | security group; policy RISEUP_AWS_2 |
| No SSH | `docs/AWS-ACCESS.md` (SSM instead of SSH) | no key pair, SSM core policy |
| A stable address and a certificate | Elastic IP + sslip.io, Caddy's automatic HTTPS | `aws_eip`; `hostname` output |
| Data on disk: 3 named volumes (`pgdata`, `baseline`, `brain-data`) plus Caddy's | all in Docker on the root disk | encrypted gp3 root disk; DLM snapshots |
| Settings and secrets per environment | `deploy/aws/env-from-ssm.py` reads one SSM prefix | `aws-ssm-secrets` (`/bos-dev`, `/bos-staging`) |
| The host's own identity to read them, nothing more | `salesops-dev-host-role` reads only `/salesops-dev/` | host role scoped to its prefix |
| Deploys from GitHub without stored keys | OIDC roles in `deploy/aws/iam/` | `aws-github-deploy-role` |
| Snapshots, alarms, budget, office hours | `docs/AWS-ACCESS.md`, `docs/DEV-SERVER.md` | `aws-ebs-snapshots`, `aws-host-alarms`, `aws-budget`, `aws-instance-schedule` |

## Not infrastructure (BOS's own deploy, after Terraform)

Building or pulling the four images (their source is in four other repos, not the zip),
`deploy/aws/salesops-v15-deploy.sh`, `scripts/seed.sh` (mints the Memory tokens),
BOS's on-host alert and build-cache timers.

## Bootcamp conditions on top (BOOTCAMP.md)

The reader and worker stay off; no Google sign-in, HubSpot, Chat or model credentials; the
fake model. On a server-shaped environment that means a staging override for
`salesops-reader`, and no one can sign in until the lead decides how (open question).
