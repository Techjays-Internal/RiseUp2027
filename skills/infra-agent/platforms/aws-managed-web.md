# Platform: one stateless web container on a managed runtime

## Use this when (evidence)
- The app is a single stateless web process that runs today on a managed host: a Next.js app on
  Vercel (`vercel.json`, `next.config.*`, no server you operate; example: an Irona-style app),
  Netlify or Render web services, Heroku web dynos.
- State lives outside the container (a hosted database such as Supabase/Postgres, object storage).
- Cite: `package.json` `scripts.build`/`start`, `next.config.*` (`output: "standalone"`),
  `vercel.json` `regions` (keep the region the app pins), the env names the code reads.

## Modules and the service decision
The managed one-container services were checked and ruled out for a new AWS account (11 Dec 2026):
- **App Runner** is closed to new customers ("AWS App Runner is no longer open to new customers ...
  AWS recommends Amazon ECS Express Mode", AWS App Runner availability-change page). The library keeps
  `modules/aws/apprunner-service` for accounts that already use App Runner; no target runtime maps to it.
- **Amplify Hosting** needs a Git connection; internal source may not be pushed to an outside Git host.
- **Lambda via OpenNext** is risky for Next.js 16 (`proxy.ts`, `after()`), and 300 s streaming routes
  exceed CloudFront's 60 s origin timeout.

So the AWS path is ECS Fargate (ARM64), which is AWS's own recommended successor:

| Need | Module | Note |
|---|---|---|
| Run the container | `ecs-cluster` + one `ecs-service` (`serverless-container`, ARM64) | streaming and `after()` work in a long-running process |
| Public HTTPS | `alb-load-balancer` + `cloudfront-distribution` | ALB idle timeout above the app's longest route |
| Image | built by infra-pilot (`build.generate` for source-only Next.js) into ECR | `output: "standalone"` keeps the image small |
| Settings | `secretsmanager-secrets`; plain `env` only for non-secret values | `NEXT_PUBLIC_*` values are compiled in at build time: they are build args, not runtime env |

State the elimination above in the review's `reason`, with the evidence files.

## dev vs staging
| Setting | dev | staging | Why |
|---|---|---|---|
| Replicas | 1 | at least 2 | ENV-004 |
| Size | cpu 256-512 / memory 512-1024 | at least cpu 512 / memory 1024 | ENV-008 |
| Autoscaling | none | 2 to 4 tasks | ENV-009 (real AWS) |
| Entry | ALB on HTTP | HTTPS via CloudFront | ENV-007 |
| Logs | module default | at least 365 days | ENV-006 |
| External services (database, auth) | a dev project of each | a separate staging project; never the live project found in the repo | identifiers in the repo point at production |

## Health check
`health_path` must return 200 without a session (Next.js: `/`, or an `app/api/health` route if
the repo has one; cite it). A redirect to a sign-in page is reported as "responding, but ...
returns HTTP ..." (`internal/health/health.go`).

## Teardown caveats
The external database and auth projects are not Terraform-managed here: destroying the stack
leaves them. CloudFront must be disabled before it can be deleted, so the destroy takes minutes.
