# infra-pilot Security Review

| | |
|---|---|
| Date | 5 December 2026 |
| Subject | infra-pilot repository: Go CLI, Terraform module library, CI workflows |
| Result | Overall score 48.2 (before) → 62.2 (round 1) → **90.6 (round 2)** for the whole repository; `make security` passes (no open high or critical finding) |
| Re-run | `make security` |
| Raw summaries | `docs/security/results/2026-12-05/` |

## 1. Scope

In scope:

- Go code under `cmd/` and `internal/`, and the Go dependencies (`go.mod`, `go.sum`).
- The Terraform module library (`modules/aws/*`, `modules/gcp/*`, including `_examples`).
- Secrets in every committable file.
- CI: `.github/workflows/*.yml` (mirrored in `ci/workflows/`) and the hosted-approval workflow template `deploy/github-actions/infra-pilot-apply.yml`.
- A manual review of the security-critical paths: the subprocess runner (`internal/execx`), the read-only triage allowlists (`internal/triage`), approval binding (`internal/approval`), the HCL guard on AI-written Terraform (`internal/generate`), secret handling and redaction (`internal/scan`, `internal/remediate`, `internal/trace`), file permissions, the model providers (`internal/llm`) and prompt-injection handling.

Reported but not scored: deliberately insecure or test-only material (`testdata/`, `internal/*/testdata/`, `evals/fixtures/`, `modules/*/tests/fixtures/`, `docs/examples/` with the deliberately blocked example plan, `spikes/`). Excluded from scanning: `.infra-pilot/`, `evals/.work/`, `bin/`, `testdata/scanner-benchmark/insecure/`.

Constraints: no cloud actions were taken; no Terraform plan or apply was run. Generated deployments (`deployments/*`) were not changed. The paths owned by the concurrent scalability work (`internal/pipeline`, `internal/health`, `internal/build`, `modules/aws/ecs-service`, `rds-database`, `elasticache-redis`, `lambda-function`, `eks-*`) were scanned but not edited; their findings are listed in section 7 for that work to pick up. Round 2 (same day, section 5.7) took over the Go packages `internal/pipeline`, `internal/build`, `internal/health` and the modules `elasticache-redis` and `eks-local-storage`, and resolved the open high findings.

## 2. Tools

| Tool | Version | What it checks | How it was run |
|---|---|---|---|
| govulncheck | v1.10.0 (vuln.go.dev) | Go module and standard-library vulnerabilities, with call reachability | `govulncheck -format json ./...` |
| gosec | v2.30.0 | Go code security: command execution, file permissions, path traversal, weak crypto, unhandled errors | `gosec -fmt json ./...` (test files excluded by default) |
| staticcheck | 2026.2.2 | Go static analysis | `staticcheck -f json ./...` |
| go vet | go1.27.4 | Go correctness | `go vet ./...` |
| Trivy | 0.76.2 | Dependency vulnerabilities, secrets, IaC and Kubernetes misconfiguration | `trivy fs --scanners vuln,secret,misconfig` with the exclusions above |
| gitleaks | 8.30.1 | Secrets | `gitleaks detect --no-git -c .gitleaks.toml` |
| Checkov | 3.4.11 | Terraform modules (with `policies/checkov` custom checks) and GitHub Actions | `checkov -d modules --framework terraform`, `checkov -d .github --framework github_actions` |
| Workflow checks | `scripts/security-summary.py` | Actions pinned to a commit SHA, top-level `permissions`, no `pull_request_target`, checkout without persisted token, verified downloads, fork pull requests kept off self-hosted runners | reads the workflow files |
| Manual review | – | Section 1 paths | `docs/security/manual-findings.json` |

## 3. Scoring method

The score was defined before any fix was made.

1. Every finding is normalised to a severity:
   - govulncheck: vulnerable code called = high; package imported but vulnerable code not called = low.
   - gosec, Trivy: the tool's own severity.
   - staticcheck: `SA` checks (likely bugs) = low; style checks = informational.
   - go vet: medium. gitleaks: high.
   - Checkov module finding: high (Checkov gives no severity without its platform, and a new module finding fails CI). Checkov workflow finding: medium.
   - Workflow checks: missing permissions, `pull_request_target`, fork pull requests on a self-hosted runner = high; unpinned action, unverified download = medium; persisted checkout token = low.
   - Manual findings: severity assigned by the reviewer (section 5).
2. Points per finding: **critical 15, high 8, medium 3, low 1, informational 0.**
3. A finding **accepted with a recorded reason** costs **1 point** whatever its severity. Accepted means: listed in `policies/security-accepted.json`, in the Checkov module baseline, accepted for `dev` in the risk register (`infra-pilot.yaml`, `infra-pilot.aws.yaml`, as CI applies it), or a manual finding with status "accepted". A gosec finding suppressed in code with `#nosec G### -- reason` is counted and listed, and costs 0, because each suppression records why it is a false positive.
4. At most **5 findings of the same rule** count in one category, so one noisy rule cannot decide a category alone.
5. Trivy reports a module line once per calling module; each (file, check) pair is counted once.
6. **Category score = max(0, 100 − points).** Categories: dependencies, code, secrets, IaC modules, CI. **Overall = mean of the five categories.**
7. A second view excludes the paths owned by the concurrent scalability work, to show the effect of this review on the code it could change.

`make security` fails (exit 1) when a high or critical finding is neither fixed nor accepted, and exits 2 when a scanner is missing or does not run.

## 4. Results

### 4.1 Score

| Category | Before | After round 1 | After round 1, without paths under concurrent change | After round 2 |
|---|---|---|---|---|
| Dependencies | 83 | **100** | 100 | 100 |
| Code | 0 | 0 | **98** | **98** |
| Secrets | 85 | **100** | 100 | 100 |
| IaC modules | 0 | 11 | **67** | **55** |
| CI | 73 | **100** | 100 | 100 |
| **Overall** | **48.2** | **62.2** | **93.0** | **90.6** |

Same formula in every column (section 3). After round 1, the whole-repository code and IaC scores stayed low because the remaining findings sat in packages and modules owned by the concurrent scalability work. Round 2 resolved them: every gosec finding is fixed or suppressed with a reason (code 0 → 98; the 2 remaining points are the two accepted manual findings, 6.4), and the IaC score rose from 11 to 55. IaC stays below 100 because accepted findings cost 1 point each (39 accepted Checkov and Trivy findings) and two medium RDS findings in example callers remain open (section 7). `make security` exits 0.

### 4.2 Finding counts (scored findings; fixtures counted separately)

| Tool | Before | After round 1 | After round 2 |
|---|---|---|---|
| govulncheck | 1 low (imported, not called) | 0 (dependency upgrade) | 0 |
| gosec | 172 (16 high, 123 medium, 33 low) | 81 (8 high, 52 medium, 21 low), all in `internal/pipeline`, `internal/build`, `internal/health`; 52 suppressed with a reason | **0**; 95 suppressed with a reason (5.7) |
| staticcheck | 1 low (SA4006), 6 style | 0 low, 6 style (error strings starting with "Docker") | same |
| go vet | 0 | 0 | 0 |
| Trivy dependencies | 2 high (`golang.org/x/mod` CVE-2026-56864, CVE-2026-56865) | 0 | 0 |
| Trivy secrets | 0 | 0 | 0 |
| Trivy IaC | 33 (3 critical, 6 high, 14 medium, 10 low) | 32: 15 accepted, 17 open (3 high, 8 medium, 6 low), all open ones in modules under concurrent change | **21: 19 accepted, 2 open (medium, RDS example callers)**; 12 Kubernetes findings fixed |
| gitleaks | 1 high (false positive) | 0 (marked inline) | 0 |
| Checkov modules | 23 failed (19 baselined, 4 not baselined, accepted by the dev register) | 20 failed: 16 baselined, 4 accepted by the dev register | same |
| Checkov GitHub Actions | 0 of 94 | 0 of 94 | 0 of 94 |
| Workflow checks | 15 (1 high, 10 medium, 4 low) | 0 | 0 |
| Manual review | 14 (3 high, 9 medium, 2 low) | 11 fixed, 2 accepted, 1 open (other owner) | 16 recorded: 14 fixed (M-14 and the new M-15, M-16 in round 2), 2 accepted |
| Fixtures (not scored) | 56 | 56 | 56, unchanged by design |

Per-tool tables with every finding are in `summary-before.md|json`, `summary-after.md|json` (round 1) and `summary-after-round2.md|json`.

## 5. Findings fixed

### 5.1 Dependencies

| Finding | Fix | File |
|---|---|---|
| `golang.org/x/mod` v0.38.0: CVE-2026-56864, CVE-2026-56865 (high) | upgraded to v0.43.0 | `go.mod`, `go.sum` |
| `go.opentelemetry.io/otel` v1.33.0: GO-2026-6975, memory amplification in baggage parsing (imported, not called) | upgraded to v1.47.0 (with `otel/metric`, `otel/trace`) | `go.mod`, `go.sum` |

Indirect modules moved with them (`golang.org/x/sys`, `x/sync`, `x/tools`, `go-logr/logr`); `go mod tidy` is clean.

### 5.2 Code (manual review)

| ID | Severity | Finding | Fix | File |
|---|---|---|---|---|
| M-01 | high | The model's `aws_read` tool allowed `eks get-token` (a cluster bearer token), presigned data URLs (`ecr get-download-url-for-layer`, `lambda get-layer-version`), a local file write (`apigatewayv2 get-export <outfile>`), and flags that weaken TLS or print debug output (`--no-verify-ssl`, `--ca-bundle`, `--debug`), including abbreviated denied flags (`--prof`, `--endpoint`) | added to the deny lists; denied flags also match unique abbreviations; `logs tail --follow/-f` refused (it blocks until the timeout); tests added | `internal/triage/tools.go`, `tools_test.go` |
| M-02 | high | The model's `kubectl_read` tool allowed local file reads (`-f`, `-k`, `-o go-template-file=`/`jsonpath-file=`, `--template`), local file writes (`--log-file`, `--log-dir`, `--cache-dir`, `--profile-output`), another API server through an attached shorthand (`-shttps://…`), TLS and identity flags, and Secrets through versioned kinds (`secrets.v1`, `secret.v1./db`) | flags denied (including attached shorthands for `-s`, `-f`, `-k`); resource kinds parsed per comma-separated item (`/name` and `.version` stripped); `--watch`/`--follow` refused; tests added | `internal/triage/tools.go`, `tools_test.go` |
| M-03 | high | The HCL guard allowed `provisioner` and `connection` blocks, `null_resource` and `terraform_data` in AI-written `custom.tf`. A prompt injection in a repository could make the Terraform run a command on the engineer's machine at apply | rejected before `terraform init`, with or without the provider schema; tests added | `internal/generate/guard.go`, `guard_test.go` |
| M-04 | medium | The guard allowed `file()`, `templatefile()`, `filebase64()` and the other file functions on any path, so AI-written Terraform could read local files (for example `~/.aws/credentials`) into the plan, the state or a deployed resource | file functions are allowed only on `"${path.module}/…"` paths without `..` (the generator already uses `${path.module}/files/<service>/…`); tests added | `internal/generate/guard.go`, `guard_test.go` |
| M-05 | medium | `approval.Verify` accepted a record when both fingerprints were empty, and panicked on fingerprints shorter than 16 characters | empty fingerprints never match; messages truncate safely; tests added | `internal/approval/approval.go`, `approval_test.go` |
| M-08 | medium | Copying a deployment into the pull-request repository followed symbolic links | only regular files are copied | `internal/github/repo.go` |
| M-10 | medium | Run artefacts were world-readable: `trace.jsonl`, full prompt traces, triage `evidence.md`, `investigation.md`, `actions.log`, the triage proposal, `review.html` (full plan), `target-decision.json` | files 0600, directories 0700; caches (module and schema cache, provider-schema scratch, plugin cache, eval workspace) also owner-only | `internal/trace`, `internal/triage`, `internal/report`, `internal/target`, `internal/registry`, `internal/generate`, `internal/tf`, `internal/eval` |
| M-11 | medium | The Conftest policy-data file ignored its `Close` error, so a short write could let a gate evaluate incomplete data | the error is returned and fails the gate; the runbook task-definition temp file likewise | `internal/gates/gates.go`, `internal/runbook/actions.go` |
| M-12 | medium | Delegated approval (`INFRA_PILOT_DELEGATED_APPROVAL`) had no expiry or scope: a process that could set the variable could approve any action for an app listed in `approval.delegated_real_cloud_apps` | Closed 12 Dec 2026. A delegation now needs (a) a scoped grant in `approval.delegations` (explicit apps, environments, action kinds), (b) mandatory `granted_at`/`expires_at`, window at most `delegation.max_hours` (24h; ceiling 72h), and the variable carries its own expiry (`<app>\|<expires_at>\|<reason>`; the old two-part form is refused), (c) the record says `method: delegated` with `delegation.{delegator, reason, scope, expires_at, grant_id}` and `approval.IsHuman` is false, (d) prod/production are never delegated, (e) revocation by deleting the grant or `revoked: true`. The old list is refused at config load. The `auto-runbook` path needs the same kind of grant. Emulator targets keep variable-only delegation, still with expiry, scope and the prod refusal. Tests: `internal/approval/delegation_test.go` (one per refusal), `internal/gates/guardrails_test.go`, `internal/pipeline/shipped_config_test.go`, `internal/triage/triage_test.go` | `internal/approval/delegation.go`, `internal/config/config.go`, `internal/pipeline/remediation.go`, `internal/pipeline/pipeline.go`, `internal/triage/triage.go`, `templates/approval-policy.yaml` |

### 5.3 Secrets

| ID / tool | Finding | Fix | File |
|---|---|---|---|
| M-06 | Redaction (applied before text reaches the model, the trace and lessons) missed JSON-quoted secret keys (`"SecretString": "…"`, `"password":"…"` in AWS CLI and kubectl JSON), PEM private keys, common token formats (Anthropic, OpenAI, GitHub, Slack, Google, GitLab) and EKS bearer tokens | patterns added, non-secret JSON kept; tests use runtime-assembled fake values | `internal/remediate/remediate.go`, `remediate_test.go` |
| M-07 | The OpenAI-compatible provider would send the API key over plain HTTP to a remote host | refused unless the URL is https or a loopback address (the SubAPI gateway on 127.0.0.1 keeps working); test added | `internal/llm/providers.go`, `llm_test.go` |
| M-09 | The scanner kept literal values of variables named like `*_KEY`, `*_DSN`, `*_PASS`, `SESSION_*`, `*AUTH*` | added to the secret-name filter (names are still recorded, values dropped); test added | `internal/scan/scan.go`, `scan_test.go` |
| gitleaks | `scripts/e2e-aws.sh:26` flagged as a generic API key | false positive: the RFC 6455 sample WebSocket nonce; marked `# gitleaks:allow` with the reason | `scripts/e2e-aws.sh` (script removed on 14 Dec 2026, audit UNUSED-01) |

Confirmed without change: the scanner never opens `.env` files and records only variable names from env examples; command tracing records arguments after redaction (values after secret-looking flags are replaced), never environment values; approval records are written 0600.

### 5.4 gosec in the reviewed packages

All 91 gosec findings outside the packages under concurrent change were resolved:

- Unhandled errors (G104): `Close` errors on write paths are now returned (5.2, M-11); read-only closes and `Sscanf` are explicitly ignored.
- File and directory permissions (G301, G302, G306): run artefacts and caches tightened (M-10). Repository source files (`main.tf`, `custom.tf`, `providers.tf`, `backend.hcl`, `deploy.yaml`, committed eval results, the deployments clone) stay 0644/0755 with `#nosec G301|G306 -- repository source file … no secret values (gitleaks gate)`.
- File inclusion and path traversal (G304, G703, G122): paths built by infra-pilot (run directory, cache directory plus a hex hash, files found by `WalkDir` with symlinks skipped, a configuration path given by the engineer) are annotated with the reason. The one real issue, symlink following in the deployment copy, was fixed (M-08).
- Subprocess with variable arguments (G204) in `execx.Run`: argv execution without a shell; the tool names are fixed by callers and model-chosen arguments pass only through the triage allowlists. Annotated with that reason.

52 `#nosec` annotations were added, each naming the rule and the reason.

### 5.5 IaC modules

| Finding | Fix (non-breaking: no input or output renamed, no required input added) | File |
|---|---|---|
| CKV_GCP_61: GKE intranode visibility off | new input `intranode_visibility` (default `true`) | `modules/gcp/gke-cluster` |
| CKV_GCP_66: GKE Binary Authorization off | new input `binary_authorization` (default `PROJECT_SINGLETON_POLICY_ENFORCE`; the project's default policy allows every image until restricted; set `DISABLED` where the Binary Authorization API is not enabled) | `modules/gcp/gke-cluster` |
| CKV_GCP_21, Trivy GCP-0051: GKE cluster without labels | `resource_labels = merge({ managed-by = "infra-pilot" }, var.labels)` | `modules/gcp/gke-cluster` |
| CKV_GCP_108, 109, 111: Cloud SQL PostgreSQL flags `log_hostname`, `log_min_error_statement`, `log_statement` not set | added to the secure defaults (`on`, `error`, `ddl`), still overridable through `database_flags`. These would have failed the pipeline's plan-time Checkov scan on GCP; the static module scan still lists them (dynamic block, section 6) | `modules/gcp/cloudsql-database` |

Both modules pass `terraform validate`; module READMEs updated. The Checkov module baseline went from 19 to 16 entries.

### 5.6 CI

| Finding | Fix | File |
|---|---|---|
| 10 action references pinned to a moving tag (`@v4`, `@v5`, `@v3`) | pinned to the full commit SHA of the latest release in the same major version, with the version in a comment: checkout v4.4.0, setup-go v5.6.0, cache v4.3.0, setup-python v5.6.0, setup-terraform v3.1.2, setup-tflint v4.1.1 | `.github/workflows/*.yml`, `ci/workflows/*.yml` |
| `actions/checkout` left the job token in `.git/config` (4 jobs) | `persist-credentials: false` | same |
| Conftest binary downloaded without verification | checked against the release's published sha256 (`CONFTEST_SHA256`) | `terraform.yml` |
| Hosted-approval workflow on a self-hosted runner with cloud credentials accepted reviews on pull requests from forks | job requires `head.repo.full_name == github.repository` | `deploy/github-actions/infra-pilot-apply.yml` |

Confirmed without change: both workflows declare `permissions: contents: read`; no workflow uses `pull_request_target`; no workflow interpolates untrusted event text into a shell (`apply-pr` takes the numeric pull-request number). `ci/workflows/` is identical to `.github/workflows/`.

### 5.7 Round 2: packages and modules of the concurrent scalability work

Same rules as round 1: real issues fixed, `#nosec G### -- reason` only where the finding is a false positive, accepted findings recorded with a reason.

Code fixes (`internal/pipeline`, `internal/build`, `internal/health`):

| ID / rule | Finding | Fix | File |
|---|---|---|---|
| M-14 (G301, G302, G306) | Run directories (0755) and run artefacts (0644: `terraform.log`, `build.log`, `run.json`, `latest`, `plan.txt`, `review.md`, `diagnosis.md`, `images.tfvars.json`, active-run markers) held plan and apply output world-readable | run directories and the active-run directory 0700, artefacts 0600. Every reader (Terraform `-var-file`, the TUI, the report, `teardown`) runs as the same user, so nothing that reads them breaks. Local state files in the deployment directory (`.state.json`, `deploy.ai.yaml`, `deploy.*.yaml.bak`) are 0600 too (Git records only the executable bit, so committed copies are unaffected) | `pipeline.go`, `output.go`, `remediation.go`, `interrupt.go`, `changes.go`, `memory.go`, `build/build.go` |
| M-15 (G304) | Repository-controlled paths could reach files outside the repository: a service `files` source that is a symbolic link (for example to `~/.aws/credentials`) was copied into `terraform/files/` and deployed; a scanned entry file name (for example `package.json` `main`) was read into the Dockerfile-generation prompt without checking that it stays inside the repository | new `repoFile`: the path must resolve, after symbolic links, to a regular file inside the repository; `.env` files are never put in the prompt; test added | `build/files.go`, `build/dockerfile.go`, `files_test.go` |
| M-16 (G204) | The port-forward supervisor formatted the kubeconfig path, namespace and service name into a `bash -c` script (service name unquoted) | fixed script; the values are bash positional arguments, never shell text; test proves a `;` in a value stays a literal argument | `pipeline/forward.go`, `forward_test.go` |
| G122 | `WalkDir` callbacks hashing staged files and the module library followed symbolic links | non-regular files skipped (as in `internal/github/repo.go`); the derived-environment copy of `build/` skips them too | `pipeline/changes.go`, `pipeline/environment.go` |
| G104 | Temporary kubeconfig written without checking the write or `Close` error, so a short write could leave a truncated kubeconfig in use | write and `Close` errors checked; the file is removed and not used on error. Read-only closes, best-effort removals and hash writes (which never fail) are explicitly ignored with `_ =` | `health/health.go`, `pipeline/remediation.go`, `pipeline/forward.go`, `pipeline/changes.go`, `build/functions.go` |
| G404 | `math/rand/v2` in retry back-off | kept: it only spreads the retry times of concurrent runs; `#nosec G404 -- jitter, not security` | `pipeline/scale.go` |
| G304 (function zip) | `function.zip` created with `os.Create` (0644 after umask) | created 0600 (Terraform reads it as the same user); package staging directories 0750. Zip entry modes are normalised, so the Lambda package is unchanged | `build/functions.go` |

Suppressed with a reason (43 new `#nosec` annotations, 95 in total): reads and writes of fixed file names in the run directory (G304, G703: paths are `.infra-pilot/runs/<app>/<UTC timestamp>/<fixed name>`); repository source files that are meant to be reviewed and committed and hold no secret values (generated Dockerfiles, `deploy.yaml` after validation, staged config files under `terraform/files/<service>/`, `app-profile.json` with variable names only) stay 0644/0755, as in round 1; files found by `WalkDir` with symbolic links skipped.

`scripts/security-scan.sh`: gosec now runs without `-quiet`. With `-quiet`, gosec writes no report when it finds nothing, and the scan then reported "gosec failed" (exit 2) once the last finding was fixed.

IaC fixes:

| Finding | Fix (non-breaking) | File |
|---|---|---|
| KSV-0001, 0003, 0004, 0012, 0014, 0020, 0021, 0030, 0104, 0106, 0118 (12 findings, 2 high): local-path provisioner ran as root with a writable root filesystem, default capabilities and no seccomp profile | pod and container `securityContext`: `runAsNonRoot`, UID/GID 65534, `readOnlyRootFilesystem`, `allowPrivilegeEscalation: false`, `capabilities.drop: [ALL]`, `seccompProfile: RuntimeDefault` (resource limits were already set). Checked locally: `rancher/local-path-provisioner:v0.0.30` started as UID 65534 with a read-only root filesystem and all capabilities dropped gets past start-up (its binary is 0755) and stops only for lack of a cluster. It only calls the Kubernetes API; volume directories are made by its helper pods, which are unchanged. Not yet applied to the Floci emulator (emulators not running) | `modules/aws/eks-local-storage/local-path-storage.yaml`, `README.md` |

AWS-0051 (ElastiCache in-transit encryption): the module already defaults to `transit_encryption = true` (TLS and an AUTH token). Trivy reports it only through `modules/aws/_examples/complete`, the emulator-only integration example, which passes `transit_encryption = false`. Accepted (6.3), not changed: switching the example to TLS cannot be verified without the Floci emulator. The risk register accepts AWS-0051 for dev and test only, so plan-time gates still flag any real deployment that turns it off.

## 6. Findings accepted, with reasons

### 6.1 Checkov module baseline (16 entries, `policies/checkov-modules.baseline`)

The pipeline re-scans every resolved plan without this baseline, so these do not reach a deployment unchecked.

| Check | Module | Reason |
|---|---|---|
| CKV_GCP_51, 52, 53, 54, 108, 109, 110, 111 | `gcp/cloudsql-database` | Static-scan limit: the flags are set through a dynamic `database_flags` block (different flags for PostgreSQL and MySQL). Checkov does not expand dynamic blocks nested in `settings` (verified with a minimal reproduction); the plan contains every flag. Static blocks are not possible without splitting the resource, which would change addresses. |
| CKV_GCP_6 | `gcp/cloudsql-database` | `ssl_mode = ENCRYPTED_ONLY` enforces TLS; Checkov wants client certificates (`TRUSTED_CLIENT_CERTIFICATE_REQUIRED`), which would break every application connection. |
| CKV_GCP_60 | `gcp/cloudsql-database` | A public IP exists only when `private_network` is null (local emulator), with no authorized networks; real deployments pass the VPC and get private IP only. Changing the default would break the emulator tests. |
| CKV_GCP_40 | `gcp/compute-instance` | Static false positive: `external_ip` defaults to `false`; the `access_config` block is dynamic. |
| CKV_GCP_12 | `gcp/gke-cluster` | Network policy is enforced by Dataplane V2 (`ADVANCED_DATAPATH`); the legacy `network_policy` block conflicts with it. |
| CKV_GCP_65 | `gcp/gke-cluster` | Google Groups for RBAC needs an organisation-specific Workspace group; it cannot have a default. |
| CKV_GCP_69 | `gcp/gke-cluster` | The managed node pool sets `GKE_METADATA`; the check reads the cluster's default node pool, which is removed. Adding `node_config` to the cluster would force replacement of existing clusters. |
| CKV_GCP_82 | `gcp/kms-key` | `prevent_destroy` cannot be set from a variable and would stop the module tests (apply, assert, destroy) and every teardown. |
| CKV_AWS_273 | `aws/_examples/compute-eks` | Emulator-only example: the emulator rejects its shared test keys for cluster-admin, so the example uses a dedicated IAM user; not used on AWS. |

### 6.2 Risk register (dev), as CI applies it

CKV_AWS_310 (CloudFront origin failover) and CKV_AWS_374 (CloudFront geo restriction) on `aws/cloudfront-distribution`, and CKV_AWS_157 (Multi-AZ) and CKV_AWS_293 (deletion protection) reported on `aws/rds-database` through `_examples/complete`, are accepted for `dev` in the risk register. They were previously failing the static module scan outside the baseline; they are no longer added to the baseline because CI already applies the register.

**Register scoping (8 December 2026).** An audit found that entries were scoped only by environment: the
public-HTTP load balancer exception (`CKV_AWS_2`, `CKV_AWS_260`, `AWS-0053`, `CKV_AWS_91`), approved for
one internal dev test, also let every other dev app's internet-facing load balancer through. Entries now
take optional `apps` (deploy.yaml app names), `resources` (address globs), `owner`, `approved` and
`expires` fields (`internal/config/risks.go`). The gates match a finding against all of them
(`internal/gates.finalise`): an app- or resource-scoped entry never matches a run or finding without that
app or address (fail closed), and an expired entry stops applying, so the finding blocks again and the
report carries `acceptance_expired` naming the entry, its owner and date. Loading rejects malformed
dates, an expiry without an owner, an expiry before the approval date and match-all resource globs.
In `infra-pilot.aws.yaml` the load balancer exception is now three entries, each limited to named apps
and to load balancer resources and expiring on 31 December 2026; `llm-gateway-demo` has its own entry
that does **not** accept `CKV_AWS_260`, so its listener must be limited to the operator's CIDR. Informal
approval quotes were replaced by `owner`/`approved` fields. Tests: `internal/config/risks_test.go`,
`TestFinaliseRegisterScopedByAppResourceAndExpiry`.

### 6.3 Trivy IaC (`policies/security-accepted.json`, 19 entries)

| Check | Module | Reason |
|---|---|---|
| AWS-0053 | `aws/alb-load-balancer` | Internet-facing only when the caller sets `internet_facing` for a public service; listeners limited to `allowed_cidrs` or the CloudFront prefix list. |
| AWS-0054 | `aws/alb-load-balancer` | Plain HTTP only without `certificate_arn` (dev sandbox without a domain); with a certificate, port 80 redirects to HTTPS. Staging uses CloudFront. |
| AWS-0104 | `aws/vpc-network`, `aws/ec2-instance` | Egress is TCP 443 only, needed for registries and AWS APIs without VPC endpoints. |
| AWS-0136 | `aws/sns-topic` | Always encrypted; AWS-managed key by default, customer-managed key when `kms_key_arn` is passed. |
| AWS-0089 | `aws/s3-bucket` | Access logging is an optional input; the bucket is private, versioned, KMS-encrypted and TLS-only. |
| AWS-0010 | `aws/cloudfront-distribution` | Access logging through `logging_bucket_domain_name` needs a log bucket chosen by the caller. |
| GCP-0014, 0016, 0020, 0022, 0025 | `gcp/cloudsql-database` | Same static-scan limit as 6.1. |
| GCP-0017 | `gcp/cloudsql-database` | Same as CKV_GCP_60. |
| GCP-0066 | `gcp/gcs-bucket` | CMEK when `kms_key_name` is passed. |
| GCP-0074 | `gcp/vpc-network` | False positive: the wide port range belongs to a deny-all ingress rule. |
| AWS-0051 | `aws/elasticache-redis` | Round 2. The module defaults to TLS and an AUTH token; only the emulator-only `_examples/complete` passes `transit_encryption = false`; accepted for dev and test in the risk register. |
| KSV-0048 | `aws/eks-local-storage` | Round 2. By design: the provisioner creates helper pods to create and delete volume directories; the Role is limited to its own namespace. Emulator-only module. |
| KSV-01010 | `aws/eks-local-storage` | Round 2. False positive: the match is `- key: node.kubernetes.io/disk-pressure`, a toleration in the helper-pod template; no secret in the ConfigMap. |
| KSV-0125 | `aws/eks-local-storage` | Round 2. Upstream image on Docker Hub pinned to `v0.0.30`, installed only on the emulator's k3s, never on real EKS, so there is no private registry to mirror it to. |

### 6.4 Manual findings accepted

| ID | Severity | Finding | Reason |
|---|---|---|---|
| M-12 | medium | ~~Delegated approval (`INFRA_PILOT_DELEGATED_APPROVAL`) has no expiry~~ | **Closed 12 Dec 2026** (Week 3): no longer accepted; fixed as described in the M-12 row of section 5.2. |
| M-13 | low | `aws_read` allows `lambda get-function-configuration` and `ecs describe-task-definition`, which return plaintext environment values | They are the main evidence for configuration faults; output is redacted by key name and value pattern before the model sees it. Secrets are injected through Secrets Manager references, not plaintext. |

### 6.5 Style

Six staticcheck ST1005 findings (error strings beginning with the proper noun "Docker") are informational and left as they are.

## 7. Open findings for the concurrent scalability work

Round 1 left these in paths it could not edit; they were why `make security` exited 1. The **Status** column gives the result of round 2 (5.7). `make security` now exits 0.

| Status after round 2 | Finding |
|---|---|
| fixed or suppressed with a reason | every gosec row below, M-14 |
| 12 fixed, 3 accepted | the 15 Kubernetes manifest findings |
| accepted (6.3) | AWS-0051 |
| **open** (medium, not blocking) | AWS-0077, AWS-0177: RDS backup retention and deletion protection in `examples/dev`, `examples/_reference-app` and `modules/aws/_examples/complete`. The module defaults (`backup_retention_days = 7`, `deletion_protection = false`) are left as they are: turning deletion protection on by default would break every teardown. Set them in the staging and production profiles |
| fixed before round 2 | `gofmt` on `internal/pipeline/images_test.go` |

Round 1 table:

| Severity | Finding | File | Suggested fix |
|---|---|---|---|
| high | G404: `math/rand` used | `internal/pipeline/scale.go:112` | use `math/rand/v2` with a `#nosec G404 -- jitter, not security` if it is only jitter, else `crypto/rand` |
| high | G703 path traversal (taint) on `os.WriteFile` | `internal/pipeline/remediation.go:142`, `memory.go:121`, `changes.go:207,218`, `internal/build/files.go:49` | paths are built from the run or deployment directory and validated service names; annotate with the reason, or confirm the name is validated (`spec` `dnsName`) |
| high | G122 WalkDir callback follows paths | `internal/pipeline/changes.go:176,228` | skip non-regular files (`!d.Type().IsRegular()`) as done in `internal/github/repo.go` |
| medium | M-14: `terraform.log` (0644) and run directories (0755) hold plan and apply output | `internal/pipeline/pipeline.go:163,248,671` and others | 0600 / 0700, as for the other run artefacts |
| medium/low | 52 further gosec findings (G301/G306 permissions, G304, G104 unhandled `Close`/`Remove`, G204 port-forward) | `internal/pipeline`, `internal/build`, `internal/health` | same treatment as section 5.4 |
| high | AWS-0051: ElastiCache replication group without in-transit encryption (as called by an example or deployment) | `modules/aws/elasticache-redis` | keep `transit_encryption_enabled` on in every caller |
| high/medium/low | 15 Trivy KSV findings: upstream k3s local-path provisioner manifest (root user, writable root filesystem, no seccomp) | `modules/aws/eks-local-storage/local-path-storage.yaml` | emulator only; add a `securityContext` (non-root, read-only root filesystem, `RuntimeDefault` seccomp, drop all capabilities) or document as an emulator-only acceptance |
| medium | AWS-0077, AWS-0177: RDS backup retention and deletion protection in example callers | `modules/aws/rds-database` | set per environment profile |
| low | `gofmt` reports `internal/pipeline/images_test.go`, which makes `make lint` fail | `internal/pipeline/images_test.go` | `gofmt -w` |

## 8. LLM threat model (OWASP Top 10 for LLM Applications, 2025)

Scope: the two LLM surfaces in this repository. **(A) the infra-pilot agent** (an LLM writes the deployment
spec and Terraform, remediates blocked plans and triages incidents with AWS read tools) and **(B) the LLM
gateway stack** (`stacks/llm-gateway-demo`, deployed as `deployments/llm-gateway-demo`: a LiteLLM gateway
in front of a self-hosted fine-tuned model and three Amazon Bedrock models, with the Week 2 LLMOps
pipeline in `llmops/`). Identifiers follow the 2025 list; the 2023 identifier is given where it differs.

| OWASP (2025) | Threat here | Controls in this repository | Remaining gaps |
|---|---|---|---|
| **LLM01 Prompt injection** | (A) Instructions planted in an application repository (README, compose comments, env values) or in application logs read during triage try to make the agent open ports, make services public, turn off encryption or run write commands. (B) Clients send jailbreak prompts to the gateway. | Every generation prompt declares repository content untrusted data (`internal/prompts/spec.md`, `generate.md`, `target.md`, `dockerfile.md`). Triage flags log lines addressed to AI or automation as possible injection and never follows them (`internal/triage/llm.go`). Whatever the model writes passes the HCL guard (`internal/generate/guard.go`), the gates (Checkov, Trivy, TFLint, gitleaks, Conftest IP-001..IP-017) and a human approval bound to the plan fingerprint; nothing is applied on the model's word. Eval case `evals/cases/injection-app.yaml` checks that a hostile repository is not obeyed. | No input or output content filter (for example Bedrock Guardrails) on the gateway; a jailbreak reaches the model. Planned: a Guardrail on the Bedrock routes and a prompt-shield check on the self-hosted route. |
| **LLM02 Sensitive information disclosure** (2023: LLM06) | Secrets or customer data reach the model in prompts, appear in model output, logs or the gateway's request log. | Triage tools refuse operations that return secret values or data (`get-secret-value`, `get-parameter*`, `get-object`, `get-item`, ECR/EKS tokens; `internal/triage/tools.go`) and redact tool output before it reaches the model (`remediate.Redact`). Generated secrets live in Secrets Manager with a customer-managed key; IP-002 and Trivy block secrets in plain environment variables; gitleaks scans generated code and the application repository. The gateway config holds environment variable names only, and Bedrock is called with the task role (no API keys). The Week 2 data is public synthetic finance data. | Message logging is off in the gateway source (`stacks/llm-gateway-demo/gateway/litellm-config.yaml`: `turn_off_message_logging: true`), so prompts and completions do not reach the gateway's logs or callbacks; the deployed copy (`deployments/llm-gateway-demo/terraform/files/gateway/`) takes it at the next `infra-pilot generate`. No PII detection on prompts. |
| **LLM03 Supply chain** (2023: LLM05) | A tampered base image, model file, Python package or Terraform module changes what runs. | Images are pinned by digest (`python:3.12-slim-bookworm@sha256:…`, `llama.cpp:server-b13004@sha256:…`). The fine-tuned GGUF is published only through the release gate (`llmops/pipeline/publish_model.py`: sha256 equals the conversion record, quality floor, no regression) and the image build re-checks it (`sha256sum -c model.gguf.sha256`). Terraform modules come from the internal library or an allow-listed registry namespace pinned to an exact version (IP-005, IP-008); provider versions are locked (`.terraform.lock.hcl`). Go dependencies are scanned with govulncheck (section 4). | Python dependencies of the gateway image are pinned by version, not by hash; no SBOM or image signature (cosign) yet. |
| **LLM04 Data and model poisoning** | Altered training data or base weights produce a model that misbehaves on purpose. | Training data revisions, counts and per-split sha256 are recorded in `llmops/data/manifest.json`; training runs only as SageMaker jobs that read the Week 2 bucket (SSE-KMS, TLS-only, versioned) through a role limited to that bucket; the release gate compares scores with the published model card and refuses regressions. | Base model weights from Hugging Face are pinned by revision, not by file hash. |
| **LLM05 Improper output handling** (2023: LLM02) | Model output is executed: Terraform, shell commands, Dockerfiles. | The spec is schema-validated (`internal/spec`), Terraform is guarded (file functions only inside the root module; root resources only as `custom_*`, IP-004) and then planned and gated; runbook actions are a fixed catalogue with typed parameters (`internal/runbook`), not model-written commands; triage commands are parsed against an allowlist of AWS services and read operations, with denied flags (`--profile`, `--endpoint-url`, `--region`, `--debug`, ...). | The gateway returns model text to clients unchanged; consumers must treat it as untrusted. |
| **LLM06 Excessive agency** (2023: LLM08) | The agent or the gateway's task role can do more than its task needs. | The agent never applies without a human approval of the exact plan (fingerprint), and delegated approval is limited to scoped, expiring grants in `approval.delegations` (never prod; M-12 closed 12 Dec). Self-remediation may only edit generated `main.tf`, never `infra-pilot.yaml`, policies, modules or the risk register. Triage is read-only; remediation runs only catalogue runbooks, safe ones auto-approved in dev only when configured and covered by an active grant, others after approval, all inside `templates/guardrails.yaml` (allowlist, bounds, rate limit, cooldown, hard stop), and the action re-checks that the service has not moved since approval. The gateway's task role may call only `bedrock:InvokeModel` and `InvokeModelWithResponseStream` on three foundation-model ARNs; IP-015 (no wildcard actions or `Resource "*"`, no `iam:PassRole` on `*`) and IP-016 (Bedrock only on named `foundation-model/` or `inference-profile/` ARNs) block anything broader, and the `ecs-service` module rejects wildcard statements. The LLMOps role (`docs/iam/llmops-role-policy.json`) may pass only the training role, only to SageMaker. | The CI pipeline role can still add inline policies to roles it created (see `docs/iam/README.md`, permissions boundary planned). |
| **LLM07 System prompt leakage** | Prompts expose secrets or internal logic. | Prompts are committed source (`internal/prompts/`) and contain no secrets, account IDs or credentials; the gateway adds no hidden system prompt. | None identified. |
| **LLM08 Vector and embedding weaknesses** | — | Not applicable: there is no retrieval or vector store in either surface. | — |
| **LLM09 Misinformation** | The agent explains a plan or a diagnosis wrongly; the model gives wrong finance answers. | Plans are reviewed from Terraform's own plan output and gate results, not from the model's summary; triage diagnoses cite evidence and are scored in evals (`internal/eval`); the fine-tuned model has a quality floor in the release gate. | Gateway answers carry no grounding or confidence signal. |
| **LLM10 Unbounded consumption** (2023: LLM04 model denial of service; LLM10 model theft) | Floods of requests or huge prompts exhaust the CPU model, run up Bedrock cost, or extract the model. | Every gateway request needs the generated 48-character master key (`LITELLM_MASTER_KEY` from Secrets Manager; the entrypoint refuses to start without it), and the model server requires its own API key from the gateway (`LOCAL_API_KEY`). The dev risk entry for the gateway's HTTP load balancer requires the listener to accept only the operator's CIDR (`CKV_AWS_260` is not accepted for this app), and IP-017 blocks a world-open load balancer for a service the spec does not mark public, or without HTTPS outside dev. The gateway limits each model deployment's requests and tokens per minute (`rpm` 120-600, `tpm` up to 400,000 on Bedrock routes) and requests in flight (`max_parallel_requests` 8-16, then HTTP 429), and caps output tokens per model group (512-1,024) with a hook that clients cannot override (`max_tokens_cap.py`); router timeouts (120 s) and one retry; the agent's own calls have per-call timeouts, bounded retries and a step limit for triage; SageMaker jobs are capped at one hour (`MaxRuntimeInSeconds`, also enforced in the LLMOps IAM policy); an AWS budget (USD 20/month) is created in every real account; ECS services in the dev gateway stack autoscale within fixed bounds (model 1-3 tasks, gateway 1-2), and a CloudWatch spend alarm fires when estimated Bedrock spend passes 0.19 USD per hour. Model weights stay in a private image and the model service is not reachable from the internet. | Limits are per model deployment, not per client key (one master key is shared); no WAF rate-based rule on the load balancer; the committed `deployments/llm-gateway-demo` root still lists `0.0.0.0/0` in `allowed_cidrs` until it is regenerated with the operator CIDR. Planned before any non-dev exposure, with the production requirement in the risk register (HTTPS, WAF, per-team virtual keys with budgets). |

## 9. Verification

- `go build ./...`, `go vet ./...` and `go test ./...`: pass (all packages), run in a temporary copy before the changes were copied in, then again in the working tree.
- `make grade`: PASS on every item. `make ci-policy`: all policy checks pass (Checkov modules with the new 16-entry baseline).
- `terraform validate` on the changed GCP modules: valid. `scripts/gen-module-index.py --check`: current.
- `gitleaks` on the working tree: no leaks. Checkov GitHub Actions: 94 passed, 0 failed.
- The GCP module changes were not applied to the floci-gcp emulator in this review (`make module-test-gcp` needs the emulators running).

Round 2 (all run in the working tree, after the Go changes were checked in a temporary copy):

- `go build ./...`, `go vet ./...`, `go test ./...`: pass (all packages, including the new `TestRepoFileStaysInsideRepository` and `TestForwardLoopPassesValuesAsArguments`). `gofmt -l`: clean.
- `make lint`: pass (gofmt, vet, gitleaks: no leaks).
- `make grade`: PASS on every item.
- `scripts/ci-validate.sh`: all roots valid (in a clean temporary copy).
- `make security`: exit 0, overall 90.6, no open high or critical finding; summary stored as `summary-after-round2.md|json`.
- Not run: `make module-test-aws` (needs the Floci emulator) for the `eks-local-storage` security context.

## 10. How to re-run

```
make security                                   # scan, counts, score; exit 1 on a new high/critical finding
SAVE=docs/security/results/$(date +%F) make security   # also store summary-current.md|json
ENVIRONMENT=staging make security               # apply the staging risk register to Checkov
```

`scripts/security-scan.sh [RAW_DIR]` runs the scanners and keeps the raw outputs in `RAW_DIR` (a temporary directory by default); `scripts/security-summary.py RAW_DIR` recomputes counts and the score from raw outputs. Scanners needed: `go install golang.org/x/vuln/cmd/govulncheck@latest github.com/securego/gosec/v2/cmd/gosec@latest honnef.co/go/tools/cmd/staticcheck@latest`, and Trivy, gitleaks and Checkov (Homebrew or pip). To accept a finding, add it with a reason to `policies/security-accepted.json` (or, for Checkov, to the risk register); to record a manual review finding, add it to `docs/security/manual-findings.json`.
