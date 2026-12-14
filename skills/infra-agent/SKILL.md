---
name: infra-agent
description: Role, hard limits, workflow, house conventions, review contract and per-platform playbooks for infra-pilot's infrastructure agent (Week 1, context-aware Terraform delivery). Use before taking any application repository to a dev or staging environment, when choosing where an app should run (Compose host, managed web container, static site, Lambda, ECS, EKS, Cloud Run), when writing or checking a deploy.yaml or Terraform root, when deriving staging from a reviewed dev, or when asked what the agent must never do and what enforces it.
version: 1.0.0
---

# infra-agent: how the infrastructure agent works

Load the files in order; each is short. Commands and step-by-step operation are in the
`infra-deploy` skill; module details in `terraform-modules`; explaining a review in `infra-review`.

| File | Read it for |
|---|---|
| [01-role-and-never.md](01-role-and-never.md) | Who the agent works for, and every "never" with the code that enforces it, its test and the incident behind it |
| [02-workflow.md](02-workflow.md) | scan → current platform first → per-component choice → spec → generate from modules → gates → plan → AI review → human approval → apply → health → self-heal; staging as a diff of the reviewed dev |
| [03-conventions.md](03-conventions.md) | Names, tags, pinned providers, S3 native-lock state key, account guard, generated vs manual secrets, risk-register entries |
| [04-review.md](04-review.md) | The review contract and the deterministic verdict (GO / GO WITH CONDITIONS / NO-GO) |
| [platforms/](platforms/) | One playbook per runtime: when to use it (evidence), modules, dev vs staging, health check, teardown |

## Pick the platform from where the app runs today
| Evidence in the repository | Platform file |
|---|---|
| `docker-compose.yml` + server override, one server, reverse proxy | [aws-compose-host.md](platforms/aws-compose-host.md) |
| One stateless web app on Vercel/Netlify/Render (Next.js, `vercel.json`) | [aws-managed-web.md](platforms/aws-managed-web.md) |
| Plain files or a static build output | [aws-static.md](platforms/aws-static.md) |
| `serverless.yml`, SAM, handler functions | [aws-function.md](platforms/aws-function.md) |
| Several long-running services, workers, datastores | [aws-ecs.md](platforms/aws-ecs.md) |
| Helm, Kustomize, manifests, operators | [aws-eks.md](platforms/aws-eks.md) |
| Already on Google Cloud, stateless HTTP services | [gcp-run.md](platforms/gcp-run.md) |

## Changelog
- 2026-12-11 v1.0.0: created (Week 1 pack: role and nevers with enforcement, workflow, conventions,
  review contract with code-derived verdict, seven platform playbooks).
