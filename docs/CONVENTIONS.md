# infra-pilot Conventions

Rules for every file in this repository. Generated code follows the same rules.

## Repository layout
```
Infra Pilot Agent/
├── cmd/infra-pilot/              CLI: one file per command group (main, deploy, inspect, pr, triage, ui)
├── internal/<package>/           Go packages, one responsibility each; tests next to code (*_test.go)
├── internal/prompts/*.md         AI system prompts (embedded)
├── modules/<cloud>/<module>/     Terraform module library (cloud = aws | gcp)
├── modules/<cloud>/_examples/    Multi-module compositions used for integration tests
├── policies/terraform/           Conftest (Rego) organisation policies + *_test.rego
├── policies/checkov/             Custom Checkov checks (Python)
├── runbooks/                     Approved remediation runbooks (YAML) used by triage
├── deployments/<app>/            Generated per application: deploy.yaml, terraform/, build/
├── deploy/github-actions/        Workflow for pull-request approval (apply-pr)
├── local/compose.yaml            Pinned local cloud emulators
├── scripts/                      infra-pilot launcher (auto-rebuild, --aws) and e2e scripts
├── testdata/                     Shared test fixtures and benchmarks
└── docs/                         Conventions and reference docs
```

## Module naming
- Path: `modules/<cloud>/<service>-<component>`, lowercase kebab-case. The service name matches the cloud's own product name.
  - AWS: `kms-key`, `vpc-network`, `ecs-cluster`, `ecs-service`, `ec2-instance`, `eks-cluster`, `eks-workload`, `lambda-function`, `apigateway-http-api`, `rds-database`, `dynamodb-table`, `elasticache-redis`, `s3-bucket`, `cloudfront-distribution`, `sqs-queue`, `sns-topic`, `secretsmanager-secrets`, `ecr-repository`, `alb-load-balancer`, `sagemaker-endpoint`, `cloudwatch-alarms`.
  - GCP: `kms-key`, `vpc-network`, `cloudrun-service`, `gke-cluster`, `gke-workload`, `compute-instance`, `cloudfunctions-function`, `cloudsql-database`, `gcs-bucket`, `cloudcdn-backend`, `pubsub-topic`, `secretmanager-secrets`, `artifactregistry-repository`, `vertexai-endpoint`.
- One module = one deployable building block with a single responsibility.

## Module files (every module)
| File | Contents |
|---|---|
| `versions.tf` | `required_version >= 1.10`, `required_providers` with lower bounds |
| `main.tf` | Resources and data sources; locals at the top |
| `variables.tf` | Every input with `description` and `type`; validation where useful; secure defaults |
| `outputs.tf` | Every output with `description`; sensitive outputs marked `sensitive = true` |
| `README.md` | Purpose, inputs/outputs summary, security defaults, emulator notes |
| `tests/<module>.tftest.hcl` | `terraform test` against the local emulator (apply, assert, destroy) |

## Terraform style
- `terraform fmt` clean. Resource labels `this` for the primary resource; descriptive snake_case labels otherwise.
- Names: `"${var.name}-<suffix>"`. Respect provider length limits (shorten with a hash when needed, see `ecs-service`).
- Every module that can encrypt accepts `kms_key_arn` (AWS) or `kms_key_name` (GCP) and uses it.
- Tags (AWS) / labels (GCP): accept `tags` / `labels` and apply them to every taggable resource.
- Secure by default: private networking, encryption at rest and in transit, least-privilege IAM, logging on, no public access unless an explicit input enables it.
- No provider blocks inside modules. No hard-coded regions, accounts or credentials.

## Generated deployments
- `deployments/<app>/deploy.yaml` (reviewed spec), `deploy.ai.yaml` (AI draft, for learning), `terraform/{main.tf, custom.tf, providers.tf, backend.hcl}`, `build/<service>/Dockerfile` when generated.
- Module labels: snake_case of the service name (`cart_service`), `kms`, `network`, `ecs_cluster`.

## Go
- `gofmt`, `go vet` clean; errors wrapped with context; no panics in library code; external commands only through `internal/execx` (hard timeouts). Existing exceptions are quick local lookups and processes that share the terminal or outlive the run (`git config`, `sysctl`, `open -a Docker`, the `less` pager, the port-forward supervisor); do not add more.
- Packages (`internal/`): `scan`, `spec`, `target`, `generate`, `registry`, `build`, `tf`, `gates`, `remediate`, `report`, `approval`, `health`, `triage`, `alerts`, `runbook`, `github`, `memory`, `llm`, `prompts`, `pipeline`, `tui`, `term`, `config`, `execx`. A new package needs a responsibility none of these owns; small helpers go into the package that uses them.
- Files: lowercase, purpose-named, no underscores except `_test.go` (e.g. `guard.go`, `routes.go`, `forward.go`). Merge small related files; a separate file marks a clear boundary (a cloud, a store backend, a command group, a stage). Test files are named after the source file they cover (`guard.go` → `guard_test.go`); no test file without a matching source file.
- One package doc comment per package, on its main file (no `doc.go`). Receivers: one short name per type, used by every method.
- Exported identifiers must have a caller outside tests; test-only seams are named for it (`WithProvider`, `WithMemory`).
- Tests: table-driven; no network or AI in unit tests (inject fakes); integration tests opt-in via environment variables (`INFRA_PILOT_TF_VALIDATE`, `INFRA_PILOT_TEST_PG`).

## Commits (when enabled)
- Conventional Commits: `feat(scope): …`, `fix(scope): …`, `docs: …`, `test: …`, `chore: …`.
