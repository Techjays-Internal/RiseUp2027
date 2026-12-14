# infra-pilot — guidance for AI coding agents

infra-pilot is a Go CLI agent for context-aware infrastructure delivery (Rise Up bootcamp, DevOps track):
repository → AI-drafted spec → Terraform from the module library → security gates → AI plan review →
**human approval** → apply → health checks → self-healing. The same stack grows over three weeks:
Week 1 Terraform delivery, Week 2 LLMOps (`llmops/`), Week 3 alert triage (`watch`, `triage`, `runbooks/`).

Start with [SUBMISSION.md](SUBMISSION.md) (what each deliverable is and where its evidence lives), then
[README.md](README.md), [ARCHITECTURE.md](ARCHITECTURE.md) and [DECISIONS.md](DECISIONS.md).

## Layout
| Path | What |
|---|---|
| `cmd/infra-pilot/`, `internal/` | The Go agent (pipeline, gates, review, approval, apply, verify, triage) |
| `modules/aws`, `modules/gcp` | Terraform module library (index: `skills/terraform-modules/MODULES.md`) |
| `deployments/<app>/` | Generated, reviewed deployments (`deploy.yaml` spec + `terraform/`); `<app>-staging` for staging |
| `policies/` | Conftest (IP-001…IP-017), custom Checkov checks, TFLint config |
| `skills/` | Agent skill pack (linked as `.claude/skills`) |
| `llmops/`, `stacks/llm-gateway-demo/` | Week 2: fine-tuning pipeline, results, and the LLM serving stack |
| `evals/`, `EVALS.md` | Agent evals and the release gate |
| `.github/workflows/` (mirror: `ci/workflows/`) | CI: terraform, evals, go, llmops, secrets |

## Verify locally
```sh
go vet ./... && go test ./...                 # Go agent
make ci-validate                              # terraform fmt + validate on every root
make ci-policy                                # conftest, checkov (risk register), tflint, blocked-plan examples
make llmops-test                              # Week 2 Python tests (creates its own venv)
go run ./cmd/infra-pilot eval --check evals/results/$(cat evals/results/LATEST)   # eval release gate
```

## Rules for agents working in this repository
1. **No secrets, real customer data, account IDs, emails or IP addresses** in code, docs, results or commits.
   Public or synthetic data only; secrets come from AWS Secrets Manager or a git-ignored `.env`.
2. **The human owns the apply.** Agents may plan and review; `terraform apply`/`destroy` and destructive cloud
   commands are blocked by the `.claude/hooks/guard-apply.sh` hook and by the approval gate. A delegated
   approval exists only within a scoped, expiring grant the engineer adds to `approval.delegations` (never prod,
   recorded as `method: delegated`, never as a human approval; `templates/approval-policy.yaml`).
3. **Real cloud only with approval.** Local emulators (Floci, `local/compose.yaml`) are the default; real AWS
   runs use the sandbox account the engineer selects and are destroyed the same day.
4. **Never weaken a gate to pass it.** Fix the code or record a scoped, owned, expiring risk-register entry
   with a reason; eval thresholds are only ever tightened.
5. Keep changes tested (`go test`, `terraform test` with mock providers, `conftest verify`, pytest) and keep
   the module index current (`python3 scripts/gen-module-index.py`).
