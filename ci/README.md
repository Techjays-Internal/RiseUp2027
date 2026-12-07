# CI workflows (mirror)

`ci/workflows/` holds identical copies of the GitHub Actions workflows in `.github/workflows/`.
The copies exist because the submission tool can require `.github/workflows/` to be moved out
during a submission. If the two differ, `.github/workflows/` is authoritative. To restore:

```
mkdir -p .github/workflows && cp ci/workflows/*.yml .github/workflows/
```

| Workflow | Jobs |
|---|---|
| `terraform.yml` | `fmt` (terraform fmt -check, incl. `llmops/infra`), `validate` (init -backend=false + validate on every module, module example, deployment root and `llmops/infra`), `test` (offline `terraform test` for every module with mock providers), `policy` (Conftest incl. the real AWS blocked-plan example, Checkov with app-scoped register skips, TFLint) |
| `evals.yml` | Eval scoring tests and the release gate on the latest committed eval result |
| `go.yml` | gofmt check, `go vet`, `go test -race ./...`, staticcheck (pinned) |
| `llmops.yml` | Python 3.12: pinned `llmops/requirements.txt`, `ruff check llmops`, `pytest llmops/pipeline/tests` |
| `secrets.yml` | gitleaks (pinned, sha256-checked) over the full history and the tree |

## Running the same checks locally

| Command | What it runs |
|---|---|
| `make ci-validate` | `scripts/ci-validate.sh`: fmt check, then init + validate on a clean copy of every root |
| `make ci-policy` | `scripts/ci-policy.sh`: `conftest verify`, `conftest test` on the committed blocked-plan example, Checkov with `policies/checkov` and the risk-register skips, TFLint |
| `make ci` | Both of the above |
| `make grade` | `scripts/grade.sh`: pre-submission PASS/FAIL checklist |

Tools and pinned CI versions: Terraform 1.17.2, TFLint 0.66.0, Checkov 3.4.11, Conftest 0.71.1.

Notes:
- Checkov skips are the IDs accepted for the `dev` environment in the risk register
  (`infra-pilot.yaml`, `infra-pilot.aws.yaml`), read by `scripts/risk-skips.py`. Set `ENVIRONMENT`
  to check another environment.
- `policies/checkov-modules.baseline` lists the 16 findings the static module scan still reports
  after the security review of 5 December 2026 (down from 19). They are static-scan limits (dynamic
  blocks, variable values) or documented design choices, each explained in
  `docs/security/SECURITY-REPORT.md`. A new finding fails CI, and the pipeline still scans every plan
  in full, without this baseline.
- Every third-party action is pinned to a full commit SHA (version in a comment), checkout does not
  persist the token, and downloaded binaries are checked against their published sha256. Update a
  pin by resolving the new tag to its commit (`git ls-remote https://github.com/<owner>/<repo> refs/tags/<tag>`).
- `make security` runs the repository security scan (`scripts/security-scan.sh`): govulncheck,
  gosec, staticcheck, go vet, Trivy, gitleaks, Checkov and workflow checks, with a score; it fails on
  a new high or critical finding.
- Local validation runs on a temporary copy, so local `.terraform/` directories are not used or
  changed. Set `CI_VALIDATE_IN_PLACE=1` to validate the working tree instead.
