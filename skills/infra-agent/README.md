# infra-agent skill pack (Week 1)

Plain Markdown that turns a general model into infra-pilot's infrastructure agent. It is
reviewable in a pull request, loadable by Claude Code (`.claude/skills/infra-agent/SKILL.md`
through the `.claude/skills -> ../skills` link) and by any other agent framework (read the
numbered files in order).

A rule that lives only in a prompt is a suggestion. The "Enforced by" column says what makes
each file binding; where nothing does yet, the file says so.

| File | Purpose | Enforced by |
|---|---|---|
| `SKILL.md` | Claude Code entry point: index and platform chooser | Claude Code skill loader |
| `01-role-and-never.md` | Role; 17 "nevers", each with enforcement, test and incident | `.claude/hooks/guard-apply.sh`, `internal/approval`, plan fingerprint, `internal/gates` (register, `GATE-ERROR`, ENV-0xx), Conftest IP-0xx in `policies/`, gitleaks, `internal/generate/guard.go`; tests in `internal/gates/guardrails_test.go` |
| `02-workflow.md` | Order of work, from scan to self-heal; staging derived from the reviewed dev | `internal/pipeline` (stage order), `internal/generate.ApplyProfile`, approval gate |
| `03-conventions.md` | Names, tags, versions, state, account, secrets, risk register | Generated `providers.tf`/`backend.hcl` (`internal/target`), `config.DeploymentName`, Conftest IP-002/IP-008, `config.AcceptedFor` (scope, owner, expiry) |
| `04-review.md` | What the engineer approves; verdict rules | `internal/report` (`ComputeVerdict`, `EnvDiff`, `ValuesToFill`), tests in `internal/report/sections_test.go`; template `skills/infra-review/REVIEW-TEMPLATE.md` |
| `platforms/aws-compose-host.md` | Compose stack on one server (BOS-style) | Library modules + gates; dedicated host module is a stated gap |
| `platforms/aws-managed-web.md` | One stateless web container (Vercel/Next.js, Irona-style) | ECS Fargate (App Runner closed to new customers; Amplify needs Git) |
| `platforms/aws-static.md` | S3 + CloudFront | `s3-bucket`, `cloudfront-distribution`; IP-006 |
| `platforms/aws-function.md` | Lambda + API Gateway | `lambda-function`, `apigateway-http-api`; IP-015 |
| `platforms/aws-ecs.md` | Several long-running services | `ecs-*` modules; ENV-001…ENV-010 in staging |
| `platforms/aws-eks.md` | Kubernetes | `eks-*` modules; `GuardFiles` local-port rules |
| `platforms/gcp-run.md` | Cloud Run | `cloudrun-service`; IP-012/013/014 |

## Compared with the reference pack it replaces
Same structure (role and nevers, workflow, conventions, review, platforms), plus: every never
names its test; the verdict, environment diff and values-to-fill are computed by code and unit
tested rather than written by the model; seven runtimes instead of two, each with dev vs staging,
health check and teardown; no client identifiers. The reference review repeated its last four
sections; the renderer writes each section once (`TestReviewMarkdownSections`).
