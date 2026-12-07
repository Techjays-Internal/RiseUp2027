# Platform: a Docker Compose stack on one AWS host

## Use this when (evidence)
- The app runs today as `docker compose` on a single server: a `docker-compose.yml` plus a
  server override (`docker-compose.server.yml`, `docker-compose.prod.yml`), a reverse-proxy
  service (Caddy, nginx, Traefik) publishing only 80/443, and a deploy script that runs
  `docker compose up -d` on the host over SSM or SSH. Example: a BOS-style stack (several app
  services, a Postgres container, named volumes).
- Cite the Compose files and the deploy script by path:line in the spec notes. Read **both** the
  base file and the server override: the override decides which profiles run on a server, what
  is published and which settings switch (for example an auth mode). A reference agent missed
  both, and its staging environment was one nobody could sign in to.

Not this platform: services that are already split and scale independently (`aws-ecs.md`), or
one stateless web container (`aws-managed-web.md`).

## Modules (library status at this commit)
| Need | Module | Status |
|---|---|---|
| Network with a public subnet for the host | `vpc-network` (`public_subnets = true`) | in the library |
| The host: Docker + Compose, SSM only (no SSH, port 22 refused), IMDSv2, encrypted gp3 root, swap, optional Elastic IP, weekday schedule for dev | `ec2-compose-host` | in the library (8 offline tests); the source bundle is uploaded to S3 by infra-pilot before apply and the host runs `docker compose up --build` |
| Public entry on 80/443 | `alb-load-balancer` in front of the host | in the library |
| Settings and secrets the server reads | `secretsmanager-secrets` (prefix `<app>/<env>`) | in the library |
| Alarms | `cloudwatch-alarms` | in the library (ECS/ALB-centred; host disk and memory alarms are a gap) |
| Disk snapshots, office-hours schedule, budget | none | not in the library: list them under **Not managed by Terraform** |

If the stack needs what the library lacks, stop and name the missing module inputs
(`01-role-and-never.md` N17). Do not write raw resources outside `custom.tf`.
Target in `deploy.yaml`: `aws` / `vm`.

## dev vs staging
| Setting | dev | staging | Why |
|---|---|---|---|
| Instance size | smallest that fits the stack's memory (cite the repo's stated minimum) | at least the production minimum the repo states | sizing evidence path:line |
| Hours | may be stopped outside working hours (manual) | always on | staging is production-shaped |
| Root disk | encrypted, module default size | encrypted, sized for data growth | named volumes live on the root disk |
| Termination protection | off | on; teardown needs an approved change turning it off first | ENV-002 intent |
| Log retention | module default | at least 365 days | ENV-006 |
| Public entry | HTTP via the ALB (dev accepted risk) | HTTPS via CloudFront, ALB `cloudfront_only = true` | ENV-007 |
| Secret prefix | `<app>/dev` | `<app>-staging/staging` | separate state and secrets |

The replica rule (ENV-004) does not apply: one host is one replica. Say so in the review.

## Health check
infra-pilot's endpoint check calls `http(s)://<entry><health_path>` for each public service
(`internal/health`). Use the proxy's health route or the main app's. Internal Compose services
are covered by the stack's own health checks after `docker compose up`, not by Terraform.

## Teardown caveats
- Termination protection must be turned off by an approved change before `infra-pilot destroy`.
- Named volumes (databases) are deleted with the root disk: snapshot first if the data must be kept.
- The images, the Compose deploy itself and any timers on the host are not managed by Terraform.
