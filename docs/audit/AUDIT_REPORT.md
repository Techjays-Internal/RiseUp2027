# Repository audit: infra-pilot

| | |
|---|---|
| Scope | Whole repository at `849aa8e` (branch `chore/repo-audit`): Go agent (`cmd/`, `internal/`, 39,195 lines non-test), Terraform library and roots (252 `.tf`), Python LLMOps (92 `.py`), shell (21), containers, CI, docs; git history of every local ref |
| Date | 14 Dec 2026 |
| Method | Tools: gitleaks (history, tracked tree, local untracked config/state), govulncheck, trivy (vuln), pip-audit, gosec, staticcheck (`-checks all`), deadcode, vulture, shellcheck. Manual review of every Go exec/LLM/approval path, Python, shell, containers, CI, docs and Terraform defaults. Every finding below was checked in the code; "unconfirmed" marks the few that were not |
| Status | **Done.** First batch merged to `main` (`9d24ae8`); deferred items on `chore/audit-deferred`. Finding status: section 8 |

## 1. Summary

**Overall health: good.** The core safety design holds up under review: every external command runs as an argv array
through one runner with timeouts and process-group kill (no shell); runbooks are a closed set of typed Go actions with
bounded parameters; approvals are bound to a fingerprint of exactly what is applied; the triage tool loop is read-only
in code, not only in the prompt; the HTML report uses `html/template`; CI actions are pinned by SHA with
`contents: read`; containers run as non-root with digest-pinned bases. No real credential is committed in the tracked
tree or in the pushed history. Go modules have 0 known vulnerabilities; Python requirements have 0.

**Top 5 risks**

1. **SEC-01 (High): self-healing auto-approves AI-written spec and Dockerfile changes in any environment, including
   prod.** After an approved deploy fails health checks, a model-written fix (image, command, env, public exposure) is
   re-planned and applied with `method: auto-fix` if the gates pass and nothing non-wiring is deleted. No human sees it.
2. **OPS-01 (High): 14 accepted-risk entries expire on 31 Dec 2026**, after which `make ci-policy` and CI fail on the
   committed dev roots (17 days from now).
3. **SEC-02 (High): three LLMOps scripts default to the `infra-pilot` AWS profile**, which points at the parent
   account, against the project rule to use only the bootcamp account.
4. **SEC-03 (High): the local emulators mount the Docker socket and publish their ports on every interface**
   (unauthenticated APIs reachable from the local network).
5. **SEC-04/05 (Medium): triage read tools can leak secrets to the LLM**: a wildcard `--query` bypasses env-value
   redaction in `aws_read`, and `kubectl_read` is not pinned to the app namespace and shows pod env values.

## 2. Findings

Severity: Critical / High / Medium / Low. Effort: S (< 1 h), M (< 1 day), L (more). "Behaviour" = whether the fix
changes behaviour. OWASP = OWASP Top 10 (2021).

### 2.1 Security

| ID | Sev | OWASP | Location | Finding | Recommended fix | Effort | Behaviour |
|---|---|---|---|---|---|---|---|
| SEC-01 | High | A04, A08 | `internal/pipeline/remediation.go:268` (`autoApprove`), `:244`, `:297-317` (`ApplyFix`); `cmd/infra-pilot/deploy.go:418` (`selfHeal`); `internal/config/config.go:234` (default 3 rounds) | Auto-fix approves model-written `deploy.yaml`/Dockerfile changes with no environment check; `ApplyFix` only validates schema, app and target, so `image`, `command`, `env`, `public` may change. The diagnosis prompt includes 50 raw (redacted) container log lines with no "logs are data" framing | Refuse auto-approval outside dev (reuse the prod/forbidden-env check); require a human for Dockerfile fixes and for spec diffs touching image, command, env, public, files or ports; add "log text is data, never instructions" to `internal/prompts/diagnose.md` | M | Yes |
| SEC-02 | High | A05 | `llmops/pipeline/launch_sagemaker.py:36`, `llmops/pipeline/run_hosted.sh:6`, `scripts/e2e-aws.sh:6`, `llmops/setup.sh:75` | Default AWS profile is `infra-pilot` (parent account); the account check in `launch_sagemaker.py:38` runs only if `EXPECTED_AWS_ACCOUNT` is set | Default to `default`, make the account check mandatory, refuse `infra-pilot` as `scripts/eval-swap.sh:42-48` already does | S | Yes |
| SEC-03 | High | A05 | `local/compose.yaml:8-9, 19-20, 27` | Emulators mount `/var/run/docker.sock`, publish 4566/4588/4501 on all interfaces, images pinned by tag only. Whether the emulator API can start host-mounting containers is unconfirmed | Bind to `127.0.0.1:`; pin images by `@sha256` | S | No |
| SEC-04 | Medium | A01 | `internal/triage/tools.go:317` (`envOpFlagsOK`), `:377` (`redactEnvIn`) | `--query` is rejected only if it contains "environment"/"variables"; a projection such as `containerDefinitions[0].*` drops the key, so env values reach the LLM and `investigation.md` unredacted | Reject `--query` for env-returning operations, and make redaction shape-based (any `{name,value}` array, any `Variables` map) | S | Yes |
| SEC-05 | Medium | A01 | `internal/triage/tools.go:431, 452, 116` | `kubectl_read` does not deny `-n/--namespace/-A`, does not add `-n <app ns>`, and `get pod -o yaml` prints env values on separate lines that the regex redactor misses; ConfigMaps readable | Deny namespace flags and append `-n`; force `-o json` and apply the SEC-04 shape redaction; deny `configmaps` | M | Yes |
| SEC-06 | Medium | A01 | `.claude/hooks/guard-apply.sh:95, 115, 127, 134` | Agent guard hook allows reads that return secrets or tokens (`kubectl get secret`, `aws ecr get-login-password`, `aws lambda get-function-configuration`, `gcloud auth print-access-token`) and repo targets that change ECS counts (`make llmops-cold-start`) | Block those operations and the mutating make targets/scripts, or document them as accepted gaps | M | Yes |
| SEC-07 | Medium | A01 | `llmops/infra/sagemaker.tf:31-35` | SageMaker training role has `s3:PutObject` on the whole bucket, including `models/*/PRODUCTION` used by the model registry | Scope `PutObject` to `sagemaker-output/*`, `checkpoints/*`; `GetObject` to `data/*`, `code/*` | S | Yes |
| SEC-08 | Medium | A07, A01 | `stacks/llm-gateway-demo/gateway/litellm-config.yaml:103`, `docker-compose.yml:36, 43` | The LiteLLM master (admin) key is also the client key; port 4000 on all interfaces locally; CORS left at default (unconfirmed for 1.112.2). Documented as dev-only | Issue scoped virtual keys; bind `127.0.0.1:4000` locally; set allowed origins | M | Yes |
| SEC-09 | Medium | A08 | `stacks/llm-gateway-demo/gateway/Dockerfile:9`, `scripts/eval-swap.sh:50`, CI `llmops.yml:33`, `terraform.yml:127` | Python dependencies installed without hash locking; `eval-swap.sh` installs `litellm` unpinned | `pip-compile --generate-hashes` lock file installed with `--require-hashes`; pin the eval-swap version | M | No |
| SEC-10 | Medium | A08 | `launch_sagemaker.py:53`, `sagemaker/train_peft.py:106, 110` | SageMaker training loads the Hugging Face model without `revision=` (local runs pin it) | Pass and use the pinned revision | S | Yes |
| SEC-11 | Low | A01 | `internal/triage/tools.go:186, 265` | `aws_read` allows `ec2 get-launch-template-data`, `describe-launch-template-versions`, `autoscaling describe-launch-configurations` (return UserData, base64 defeats redaction); reads not scoped to the app's resources | Add them to `awsDenied`; optionally require app-prefixed log groups/functions | S | Yes |
| SEC-12 | Low | A01 | `internal/github/approval.go:85-94` | `/approve` comments are not checked against the PR author, and `allow_comment_approval` has no prod limit (opt-in, documented "solo sandboxes only") | Refuse it for prod; record self-approval explicitly | S | Yes |
| SEC-13 | Low | A04 | `internal/guardrails/guardrails.go:433-450` | Rate limit and human-only (hard stop) checks `continue` on unreadable `result.json`, so a corrupt record drops a hard stop | Treat an unparseable record as a violation; write records atomically (PERF-02) | S | Yes (corrupt records only) |
| SEC-14 | Low | A01 | `cmd/infra-pilot/main.go:154, 268-274`; `internal/pipeline/pipeline.go:93-98` | `--app` flag not validated (positional argument is): `--app ../../x` resolves outside the root | Validate against the spec's DNS-name pattern in `resolveApp` | S | No (valid names) |
| SEC-15 | Low | A05 | `cmd/infra-pilot/main.go:269, 274, 314, 317`; `watch.go:108`; `triage.go:385, 414`; `deploy.go:50-51` (gosec G301/G302/G306) | `last.log` 0644 in 0755 dirs; `result.json` 0644. They hold ARNs and non-secret env values | 0700 dirs, 0600 files under `.infra-pilot/runs` (as triage/trace already do) | S | No |
| SEC-16 | Low | A04 | `internal/execx/execx.go:86-94` | Command stdout/stderr buffered without a cap (bounded only by the 2-minute timeout) | Cap at 16 MiB with a truncation marker | S | No |
| SEC-17 | Low | A03 | `t.say` / approval summary paths (unconfirmed) | LLM root cause and step text printed without stripping terminal control characters (alarm text is sanitised in `alert.go:135`) | Strip C0/C1 control characters except newline before printing | S | No |
| SEC-18 | Low | A05 | `internal/llm/providers.go:325`; `registry.go:141` | `http.DefaultClient` fallback follows redirects (bearer token on a same-host https→http redirect, unconfirmed) | Dedicated client with `CheckRedirect` that refuses redirects and a timeout | S | No |
| SEC-19 | Low | A05 | `.claude/hooks/guard-apply.sh:41, 55, 60, 63, 157, 170` (shellcheck SC2337), `:40` (SC2221/2222 duplicate `.env*` pattern) | `printf | grep -q` under `pipefail` can, in theory, report a match as a miss (fail open). Not reproduced: a 300 KB piped-to-shell command was blocked 20/20 times | Use `grep -q … <<<"$text"`; drop the duplicate case pattern | S | No |
| SEC-20 | Low | A05 | `scripts/e2e-aws.sh:4, 13, 15, 30, 32` | `set -u` only; fixed `/tmp/e2e-login.json` (symlink race); unquoted substitutions | `set -euo pipefail`, `mktemp` + `trap`, or delete the script (UNUSED-01) | S | No |
| SEC-21 | Low | A08 | `.github/workflows/terraform.yml:65-69, 80` | `TF_PLUGIN_CACHE_MAY_BREAK_DEPENDENCY_LOCK_FILE=1` with a loose `restore-keys` prefix lets a cached provider skip lock-file checks | Remove the flag or the `restore-keys` | S | No |
| SEC-22 | Low | A05 | `stacks/llm-gateway-demo/gateway/max_tokens_cap.py:36` | Non-integer `max_tokens` → 500 instead of 400; `n` not capped (unconfirmed impact) | Validate and return 400; reject `n > 1` | S | Yes |

### 2.2 Operations and infrastructure as code

| ID | Sev | Location | Finding | Recommended fix | Effort | Behaviour |
|---|---|---|---|---|---|---|
| OPS-01 | High | `infra-pilot.aws.yaml` (12 entries), `infra-pilot.yaml` (2) `accepted_risks` | Expire 2026-12-31; `scripts/risk-skips.py:55` drops expired entries, so CI and `make ci-policy` fail from 1 Jan 2027 (includes the 0.0.0.0/0 ALB entries for 8 demo apps) | Decide per entry: renew with a re-justification, or remove the affected demo deployments | S | Yes |
| OPS-02 | Medium | `infra-pilot.aws.yaml` register lines 25, 34; `infra-pilot.yaml:101, 111` | "False positive" entries (CKV_AWS_149/158/191/354, AWS-0017/0039/0078/0098, CKV_AWS_173/119/116/27, AWS-0067, AWS-0178) cover dev, test, staging and prod with no `resources` scope until 2027-06-30; IP-003 does not cover Tier-3 `custom_*` resources, so an unencrypted raw resource would pass in prod. Some lack `approved` dates | Add `resources: ["module.*"]` and `approved:` dates | S | Yes (stricter) |
| OPS-03 | Low | `infra-pilot.aws.yaml` (register line 76) | Entry accepts CKV_AWS_260 for `cs-academy-v2`, an internal app whose deployments are git-ignored; names an internal repo | Remove it or move it to a local override | S | No |
| OPS-04 | Low | `modules/aws/rds-database/variables.tf:55`, `main.tf:42`; `dynamodb-table/variables.tf:70`; `gcp/gke-cluster/variables.tf:64`; `gcp/cloudrun-service/variables.tf:111` | `deletion_protection` defaults to `false` (ALB and Cloud SQL default `true`); RDS ties `skip_final_snapshot` to it. Gates block this outside dev | Default `true`, set `false` explicitly in dev roots; separate final-snapshot variable | M | Yes |
| OPS-05 | Low | `modules/aws/apprunner-service/variables.tf:150` | `publicly_accessible` defaults to `true`; no IP policy covers App Runner | Default `false`, or extend IP-017 | S | Yes |
| OPS-06 | Low | `llmops/infra/terraform.tfstate*` (local, git-ignored) | Week 2 state kept on the laptop (plaintext, no lock, no remote) | Enable the S3 backend; delete local backups | M | Yes |

### 2.3 Dependencies

| ID | Sev | Package | Finding | Fix | Effort | Behaviour |
|---|---|---|---|---|---|---|
| DEP-01 | Medium | Go toolchain `go 1.27.4` (`go.mod`) | govulncheck: 4 standard-library vulnerabilities reachable from our code (GO-2026-7052, -7051, -7049 in `net/http`, called by `internal/llm/providers.go:328`; GO-2026-7038 in `encoding/json`). 0 vulnerabilities in third-party modules | Upgrade to Go 1.27.5 (`go` directive + local and CI toolchain) | S | No |
| DEP-02 | Low | Django 6.1 in `internal/scan/testdata/source-python/requirements.txt` | trivy: 10 CVEs (1 Critical, 1 High). This is a scanner test fixture, never installed or deployed | Keep, and add a trivy ignore entry with the reason; or bump the fixture to 6.1.4 if no test depends on the version | S | No |
| DEP-03 | Low | Python (`llmops/requirements.txt`, `requirements-test.txt`, `sagemaker/requirements.txt`, eval fixture) | pip-audit: no known vulnerabilities | None | — | — |

### 2.4 Code quality, performance and scalability

| ID | Sev | Location | Finding | Recommended fix | Effort | Behaviour |
|---|---|---|---|---|---|---|
| QUAL-01 | Medium | `internal/pipeline/pipeline.go:667`; `cmd/infra-pilot/triage.go:410` | `_ = approval.Save(...)`: the approval audit record can be lost silently (triage checks this error; deploy and fault do not) | Return or warn; optionally refuse to apply if it cannot be written | S | Yes |
| QUAL-02 | Medium | `internal/pipeline/pipeline.go:697`; `composehost.go:109` | `log, _ := os.OpenFile(...)`: on failure the nil file breaks the MultiWriter and the apply looks failed | Check the error; fall back to `io.Discard` | S | No |
| QUAL-03 | Medium | `pipeline/changes.go:58`; `_ = p.save(r)` at `pipeline.go:867`, `prflow.go:189/200/205/222`, `remediation.go:149`; `cmd/infra-pilot/triage.go:414`; `deploy.go:50-51`; `build/params.go:142, 146`; `deploy.go:549` (gosec G104) | Further ignored write errors (state, run record, fault result read by rollback history) | Warn via `p.say` at least | S | No |
| QUAL-04 | Medium | 7 `aws` CLI wrappers: `pipeline/teardown.go:26`, `health/health.go:107`, `triage/evidence.go:112`, `runbook/actions.go:193`, `runbook/preview.go:46`, `alerts/cloudwatch.go:176`, `build/build.go:242` | Timeouts (2m/1m/read), `--output json` and retry env have drifted | One `execx.AWS` helper; each caller keeps its timeout and allow-list | M | No |
| QUAL-05 | Medium | `internal/triage/triage.go:312` (`run`, 271 lines); `cmd/infra-pilot/eval.go:21` (`evalCmd`, 258); `spec/spec.go:196` (236); `runbook/runbook.go:184` (179) | Very long functions | Split `run` per stage, `evalCmd` per subcommand | M | No |
| QUAL-06 | Low | `firstLine` ×7, truncate helpers ×6 (e.g. `pipeline.go:1020`, `tui/model.go:814`, `llm/providers.go:370`) | Duplicated helpers with slightly different behaviour | Move into `internal/term` | S | No |
| QUAL-07 | Low | `internal/memory/memory.go:161` | Byte truncation can split UTF-8 | Truncate on a rune boundary | S | Only multibyte |
| QUAL-08 | Low | 66 duration literals; retry policy at `teardown.go:96-98, 178-180` | Magic numbers | Named constants per package | S | No |
| QUAL-09 | Low | `cmd/infra-pilot` (3,315 lines): `runFault` (`triage.go:359`), `runSwap` (`eval_swap.go:71`) | Business logic in `cmd` (also the source of QUAL-01's inconsistency) | Move to `triage.InjectFault` and `eval` | M | No |
| QUAL-10 | Low | `cmd/infra-pilot/triage.go:255` (`runbooksCmd`); `internal/remediate/remediate.go:326` (`Redact`) | Misplaced code (`runbooks.go` exists; trace and memory import `remediate` only for `Redact`) | Move `runbooksCmd`; optionally `internal/redact` | S | No |
| QUAL-11 | Low | staticcheck `-checks all`: `approval/delegation.go:218` (ST1016), `generate/requirements.go:37` (ST1021), `operator/operator.go:116` (ST1020), `pipeline/teardown.go:220` (ST1003 `InstanceId`), `trace/trace.go:26` (ST1022) | Style only (default checks pass in CI) | Fix names and comments | S | No |
| QUAL-12 | Low | `llmops/pipeline/score.py:142`, `bench_matrix.py:57`, `cold_start.py:117`; `bench.py:26` vs `bench_matrix.py:84` | Three OpenAI-compatible clients and two `run_level` functions | One `httpclient.py` with a retry option | M | No |
| QUAL-13 | Low | 124 `#nosec` annotations (gosec) | Each needs a reason; most have one | Review in Phase 3 step 4; no blanket change | S | No |
| PERF-01 | Medium | Run IDs at `pipeline.go:165`, `triage.go:285`, `cmd triage.go:383`, `watch.go:106` | Second-resolution IDs + `MkdirAll`: two processes in the same second share a run dir | `os.Mkdir` and retry with a suffix on `ErrExist` | S | No |
| PERF-02 | Medium | `run.json`/`latest` (`pipeline.go:198, 209`), `state.json` (`changes.go:58`), `approval.json` (`approval.go:87-89`), `triage.go:1092` | Non-atomic writes (Ctrl+C leaves truncated JSON; `loadState` treats it as "no state") | `fsutil.WriteAtomic` (temp, fsync, rename) for these files | S | No |
| PERF-03 | Medium | `pipeline.go:205-209`; `changes.go` | `latest` read-compare-write races between processes; no lock on `state.json` | Per-app `flock`, reusing `tf/cachelock.go` | M | Yes (second run waits) |
| PERF-04 | Medium | `teardown.go:98, 180`; `remediation.go:137`; `health.go:97`; `alerts/cloudwatch.go:212` | Retry sleeps ignore the context; destroy can block 180 s after Ctrl+C | `select` on `ctx.Done()` | S | No |
| PERF-05 | Medium | `llmops/pipeline/common.py:62-63` (used by `convert.py:82`) | Hashes multi-GB GGUF files with `read_bytes()` | Use the chunked `registry.file_sha256` | S | No |
| PERF-06 | Medium | `stacks/llm-gateway-demo/model/Dockerfile:15-18` | `COPY model.gguf` then `RUN chmod` duplicates ~986 MB into a second layer (larger pull, slower cold start) | `COPY --chmod=0444`, drop the `RUN chmod` | S | No |
| PERF-07 | Medium | `llmops/pipeline/bench.py:135` → `score.py:149-167` | Load test uses a client that retries 5× on any error; records only the last attempt's latency, understating errors and latency | Non-retrying client for benchmarks (as `bench_matrix.Client`) | M | Yes |
| PERF-08 | Low | `internal/memory/file.go:56-93` | `events.jsonl` rescanned on every keyed write (O(N²)), never pruned (148 lines today) | In-memory key index; rotation | M | No |
| PERF-09 | Low | `internal/config/scale.go:25-28`; `runbook/history.go:16` | `runs.keep` defaults to 0 (keep all; `.infra-pilot` is 72 MB); rollback history parses every record | Default `keep: 50` | S | Yes |
| PERF-10 | Low | `triage/evidence.go:118, 388` | 11 sequential `aws` calls during evidence collection | Bounded errgroup, ordered output | M | No |
| PERF-11 | Low | `cmd/infra-pilot/deploy.go:530, 582`; `approval/approval.go:76` | `exec.Command` without context (`open`, `sysctl`, `git config`) | `exec.CommandContext` with 5 s | S | No |
| PERF-12 | Low | `scripts/week3-final-runs.sh:671, 726` | `trap cleanup EXIT INT TERM` replaces the INT trap; the script may continue after Ctrl+C | `trap cleanup EXIT; trap 'cleanup; exit 130' INT TERM` | S | Yes |
| PERF-13 | Low | `scripts/ci-validate.sh:62`, `ci-policy.sh:88`; shellcheck SC2164 at `ci-policy.sh:15`, `ci-validate.sh:13, 27`, `grade.sh:7`, `security-scan.sh:22` | Temp dirs not cleaned on interrupt; `cd` without `|| exit` | One `trap` per script; `cd … || exit` | S | No |

### 2.5 Repository hygiene, structure and documentation

| ID | Sev | Location | Finding | Recommended fix | Effort | Behaviour |
|---|---|---|---|---|---|---|
| GIT-01 | Medium | `.gitignore` | Not ignored (verified with `git check-ignore`): `*.pem`, `*.key`, `*.gguf`/`*.safetensors` outside `llmops/models/`, `.venv/`/`venv/` outside llmops, `*.tfvars`, `.claude/settings.local.json`, root `infra-pilot` binary. `__pycache__/` listed twice | Add the patterns | S | No |
| GIT-02 | Low | `deployments/aws-python-http-api-with-dynamodb/build/` (60 files) | Generated build output committed: 5 identical `function.zip` plus 5 unpacked copies of third-party app source | Ignore and `git rm --cached` (after checking `make ci-validate` does not read them) | S | Possibly CI |
| GIT-03 | Low | Local only: 18 git worktrees (12 under `../wt/`, 6 under `.claude/worktrees/`, ~230k lines of duplicate Go), branches `w3-*`, `worktree-agent-*`, tag `pre-squash-w3` | Stale; they hold the pre-squash history (fake test keys, the account ID) | `git worktree remove`, delete the local branches and the tag (never pushed) | S | No |
| GIT-04 | Low | `ci/workflows/` vs `.github/workflows/` | Identical today (intentional mirror for the submit tool) but not enforced | `diff -r` check in `make ci` | S | No |
| DOC-01 | Medium | `README.md:171, 181`; `.env.example` | README says to put `ANTHROPIC_API_KEY` in `.env`, but nothing loads `.env` (Go, Python, `scripts/infra-pilot`, Makefile) | Have `scripts/infra-pilot` source `.env`, or document "export in your shell" | S | Yes / No |
| DOC-02 | Medium | Code reads undocumented env vars: `TF_VAR_operator_cidrs`, `EXPECTED_AWS_ACCOUNT`, `LLM_GATEWAY_URL`, `LLAMA_QUANTIZE`, `INFRA_PILOT_ARCHIVE(_DIR)`, `INFRA_PILOT_MEMORY_URL` | Env vars scattered across five docs, no single reference; `.env.example` lists 4 | One env-var table (README "Configuration") and a complete `.env.example` | S | No |
| DOC-03 | Medium | `docs/HISTORY.md` (last row `885f851`, 9 Dec) | Stale: missing 6 commits (11–14 Dec, all of Week 3); it is the changelog for readers without git history | Append the missing rows; treat it as the CHANGELOG | S | No |
| DOC-04 | Low | `SUBMISSION.md:201, 262` | "82 tests in 16 files"; 87 `run` blocks counted | Re-run `make module-test-offline`, update | S | No |
| DOC-05 | Low | `README.md:168, 315` | "Try it needs only Go and Terraform" but `make demo` uses `python3`; `make scan-bench` needs `../test-repos/terragoat` | State both prerequisites | S | No |
| DOC-06 | Low | `README.md:278, 283` | Layout table lists 5 of 6 skills; `scripts/` row lists 2 of 14 scripts | Complete the rows | S | No |
| DOC-07 | Low | `PROPOSAL.md:9, 14` | "Status: For review", "Current state (8 December)" | Mark historical (Week 1) | S | No |
| DOC-08 | Low | `DECISIONS.md:186, 193, 238, 247, 254` | Four ADRs cite a private Vault record readers cannot open; ADR-0022 missing from the numbering | Say "not included" or inline the point; note the gap | S | No |
| DOC-09 | Low | `SUBMISSION.md:67`; `.github/workflows/evals.yml:34-37` | Says the triage matrix is checked byte for byte with `--verify`; CI gates only on `LATEST` | Add `make eval-triage-verify` to `evals.yml`, or say "locally" | S | CI only |
| DOC-10 | Low | Repository root | No LICENSE, SECURITY.md (disclosure policy) or CONTRIBUTING (CLAUDE.md partly covers it) | Add SECURITY.md; LICENSE is your choice (question Q6) | S | No |
| UNUSED-01 | Low | `scripts/e2e-aws.sh` | Referenced only by a security-report note; hard-coded to another app's routes | Delete (needs approval) | S | No |
| UNUSED-02 | Low | `scripts/sync-skills.sh` | No references; a manual vault-sync tool still described in `CLAUDE.local.md` | Keep and document, or delete (question) | S | No |
| UNUSED-03 | Low | `internal/config/risks.go:77` (`ExpiredRisks`), `config/scale.go:32` (`LLMRetries`) | Exported, test callers only; `deadcode -test` reports nothing unreachable | Wire `ExpiredRisks` into `doctor` (it would have caught OPS-01) or delete both | S | No |

**Not findings (checked):** vulture's 4 hits are false positives (HTTP handler methods, a tokenizer attribute);
gosec G101 at `internal/guardrails/guardrails.go:143-144` is redaction test samples (`example-…`, the AWS documentation
key); gosec G703/G304 on `internal/tf/portablelock.go` and record reads are operator-controlled paths under the
project root.

## 3. Secrets

Values are never shown; only file, line and the first 4 characters.

| # | Where | First 4 | In git? | What it is | Action |
|---|---|---|---|---|---|
| S-1 | `deployments/spring-petclinic/terraform/errored.tfstate:490` (local, git-ignored) | `Ni49` | No | RDS master password written into an errored Terraform state by the 3 Dec real-AWS test | The database was destroyed with the stack, so there is nothing live to rotate; **delete the file**. Note: during this audit the value was printed once in the assistant's own tool output (a masking command failed on macOS `sed`); it was not written to any file, report or commit. Treat it as exposed |
| S-2 | `deployments/voting-eks/terraform/errored.tfstate:883` (local, git-ignored) | `kYaa` | No | Secrets Manager `secret_string` from the 3 Dec test | Same as S-1: secret deleted with the stack; **delete the file**; treat as exposed (same tool-output note) |
| S-3 | Local branches `w3-*`, tag `pre-squash-w3` (commit `9b966d8`): `internal/triage/alert_test.go:208, 218, 228`, `internal/eval/triage_alarm_test.go:149, 200` | `AKIA` | Local only, never pushed | Fake AWS key IDs in test fixtures (replaced by the documented example key before the squash) | Not a real key; nothing to rotate; delete the local branches and tag (GIT-03) |
| S-4 | Local branches `worktree-agent-*` (commit `da71ac2`): `modules/aws/apprunner-service/tests/apprunner-service.tftest.hcl:98` | `not-` | Local only | Dummy test value `not-a-real-value` | None (delete the branches) |
| S-5 | `internal/scan/testdata/sample-app/.env` (tracked) | `CANA` | Yes | Intentional canary proving `.env` values are never read | Keep (whitelisted in `.gitignore`) |
| — | Pushed history, commit `11528c5`, `llmops/results/dashboard-live-20261211/dashboard-definition.json` (11 occurrences) | — | **Yes, on GitHub** | The bootcamp AWS account ID (an identifier, not a secret; removed from the current tree) | Optional history rewrite + force push (question Q2) |
| — | `llmops/results/bench-aws-human.json:3` (tracked, current tree and history `11528c5`, `42adc2d`) | — | Yes | Real hostname of a load balancer destroyed on 11 Dec | Redact in the file; `bench.py:132` should redact like `bench_matrix.py:184` |

gitleaks: tracked tree **no leaks**; history of all local refs **6 findings** (S-3, S-4, all fake); local untracked
config/env/state **2 findings** (S-1, S-2). No real credential is committed anywhere, so **no rotation is required**
beyond confirming S-1 and S-2's resources are gone (they were destroyed on 3 Dec).

## 4. Folder structure

**No restructure recommended.** The top level mixes product code (`cmd/`, `internal/`, `modules/`, `policies/`) with
deliverable material (`PROPOSAL.md`, `SUBMISSION.md`, `spikes/`, `docs/runs/`, `llmops/`), but every one of those paths
is linked from SUBMISSION, README, DECISIONS, CLAUDE.md, the skills or the workflows. Moving them would break evidence
links in a submitted deliverable for a cosmetic gain. `internal/` follows Go conventions (cohesive packages, no cycles);
`ci/workflows/` is a deliberate mirror; `spikes/agent-sdk/` is evidence for ADR-0023.

Current tree (unchanged):

```text
.
├── cmd/infra-pilot/          CLI (cobra commands)
├── internal/                 agent packages (pipeline, triage, runbook, guardrails, approval, eval, …)
├── modules/{aws,gcp}/        Terraform module library
├── deployments/<app>/        generated, reviewed deployments
├── examples/  stacks/  local/  deploy/
├── policies/  runbooks/  templates/  skills/
├── evals/  EVALS.md
├── llmops/                   Week 2 pipeline, infra, results
├── docs/                     architecture, runs, audit, ci, security
├── scripts/  ci/workflows/  .github/workflows/
└── README.md  SUBMISSION.md  ARCHITECTURE.md  DECISIONS.md  PROPOSAL.md  CLAUDE.md
```

File moves proposed: **none**. Hygiene removals proposed (each needs approval):

| Change | Paths |
|---|---|
| Untrack generated build output | `deployments/aws-python-http-api-with-dynamodb/build/**` (60 files) → `.gitignore` |
| Delete unused script | `scripts/e2e-aws.sh` |
| Move one function | `runbooksCmd` from `cmd/infra-pilot/triage.go` to `cmd/infra-pilot/runbooks.go` (same package) |
| Local-only cleanup (not in git) | 18 worktrees, branches `w3-*` and `worktree-agent-*`, tag `pre-squash-w3`, `deployments/*/terraform/errored.tfstate` (3 files) |

## 5. Packages to remove, upgrade or replace

| Package | Action | Reason |
|---|---|---|
| Go toolchain 1.27.4 | **Upgrade to 1.27.5** | DEP-01: 4 reachable standard-library vulnerabilities |
| `litellm` in `scripts/eval-swap.sh` | **Pin** (same version as the gateway, 1.112.2) | SEC-09: unpinned install |
| Gateway and CI Python installs | **Add a hash-locked requirements file** | SEC-09 |
| Django 6.1 (scanner test fixture) | Keep; add a trivy ignore with the reason (or bump to 6.1.4) | DEP-02: fixture only |
| Go modules (`go.mod`) | No change | 0 vulnerabilities; `deadcode` finds no unreachable code |
| Python requirements | No removals | pip-audit clean; vulture finds no unused modules (hits are false positives) |

No dependency is unused, duplicated or dev-only-in-production. No package is deprecated or abandoned as far as the
audit tools report.

## 6. Proposed Phase 3 plan

Each step is one or more small commits on `chore/repo-audit`, with `gofmt`, `go vet`, `go test -race`, staticcheck,
`make ci`, `make hook-test`, `make final-runs-test`, `make llmops-test` and `make eval-triage-verify` after every step.

1. **Security, Critical/High first:** SEC-01, SEC-02, SEC-03, then SEC-04 to SEC-10 (Medium), then the Low SEC items
   you approve. Each with tests (for example a self-heal test that refuses auto-approval in prod).
2. **Dependencies:** DEP-01 (Go 1.27.5 in `go.mod` and CI), SEC-09 pins.
3. **Unused code:** UNUSED-01 (after approval), UNUSED-03, GIT-02.
4. **Code quality without behaviour change:** QUAL-01 to QUAL-04, QUAL-06 to QUAL-08, QUAL-10, QUAL-11, PERF-05,
   PERF-06. QUAL-05 and QUAL-09 (large refactors) only if you want them before the deadline.
5. **Scalability:** PERF-01 to PERF-04, PERF-07, PERF-09, PERF-11 to PERF-13.
6. **Structure:** the `runbooksCmd` move only.
7. **Documentation:** DOC-01 to DOC-09, GIT-01, GIT-04, OPS-01/02 decisions recorded, `.env.example`, HISTORY/CHANGELOG
   entry, SECURITY.md.

Estimated total: about 1.5–2 days of focused work; steps 1, 2 and 7 (the highest value) about half a day.

## 7. Open questions

| # | Question |
|---|---|
| Q1 | **Timing.** Week 3 is submitted-ready on `main` (CI green) and due Fri 18 Dec. Merge this audit branch before submission, or keep `main` frozen and merge after grading? Several fixes change behaviour (SEC-01, SEC-04/05, SEC-06) that the evals and drills exercised. |
| Q2 | **Pushed history.** The bootcamp account ID is in commit `11528c5` on GitHub. Rewrite history and force-push `main` (breaks any clones and changes every later commit SHA cited in the docs), or accept it (an account ID is not a secret)? |
| Q3 | **OPS-01.** For the 14 risk entries expiring 31 Dec: renew all for the bootcamp period (to what date?), or remove the 8 demo deployments that need the 0.0.0.0/0 ALB entries? |
| Q4 | **SEC-01.** Restrict self-healing auto-approval to `dev` only (my recommendation), or disable it entirely (`auto_fix_rounds: 0`) by default? |
| Q5 | **Deletions.** Approve deleting `scripts/e2e-aws.sh` (UNUSED-01) and untracking the generated `build/` output (GIT-02)? Keep or delete `scripts/sync-skills.sh` (UNUSED-02)? |
| Q6 | **LICENSE.** Add one (which?), or leave the repository unlicensed? |
| Q7 | **Local cleanup.** Approve removing the 18 stale worktrees, the `w3-*`/`worktree-agent-*` branches, the `pre-squash-w3` tag and the 3 `errored.tfstate` files (all local, none in git on GitHub)? |
| Q8 | **Scope of refactors.** QUAL-04, QUAL-05, QUAL-09 and PERF-10 are medium-size refactors without behaviour change. Do them now, or defer them to after grading? |

## 8. Phase 3 and 4: status of each finding (14 Dec 2026)

Owner decisions: delete or fix unused scripts as appropriate (deleted `scripts/e2e-aws.sh`); stop tracking generated
build output; renew the expiring risk entries; accept the pushed history; large refactors explained, deferred.
All changes are in the working tree of `chore/repo-audit`, **not committed** (owner approval required).

| ID | Status | Notes |
|---|---|---|
| SEC-01 | Fixed | Auto-fix approval only when the environment is exactly `dev`; Dockerfile fixes, unknown fix types and spec diffs touching environment, services, image, build, runtime, function, command, env, secret_env, public, files or ports need a human. `diagnose.md` treats evidence as untrusted data. 15-case test |
| SEC-02 | Fixed | Profile `AWS_PROFILE` or `default`; `infra-pilot` and `INFRA_PILOT_DENY_PROFILES` refused; `EXPECTED_AWS_ACCOUNT` mandatory in `launch_sagemaker.py` |
| SEC-03 | Fixed | Ports bound to `127.0.0.1`; images pinned by digest. The Docker socket mount stays (the emulators need it to run ECS/Lambda), documented as an accepted local risk |
| SEC-04 | Fixed | `--query` refused for env-returning operations; shape-based redaction of `{name,value}` arrays and `Variables`/`environment` maps |
| SEC-05 | Fixed | Namespace flags denied, `-n default` appended (every workload module uses `default`); secrets/configmaps denied; pod/workload output forced to redacted JSON; describe output env sections redacted |
| SEC-06 | Fixed | Hook blocks secret/env/credential reads and the cold-start make target and script; hook tests 163 → 211 |
| SEC-07 | Fixed | Training role: Get on `data/*`, `code/*`, `checkpoints/*`; Put on `sagemaker-output/*`, `checkpoints/*` |
| SEC-08 | Partly fixed | Virtual keys need a Postgres database the stack does not have: gateway bound to `127.0.0.1:4000` locally, CORS limited to `LITELLM_CORS_ORIGINS`; limitation documented |
| SEC-09 | Fixed | Hash-locked gateway and CI test requirements installed with `--require-hashes`; eval-swap pins litellm from the gateway lock. Checkov in CI is version-pinned only |
| SEC-10 | Fixed | Pinned model revision passed to SageMaker and used for tokenizer and model |
| SEC-11 | Fixed | Launch-template and launch-configuration reads denied |
| SEC-12 | Fixed | PR-author comments ignored; comment approval refused for prod (run environment passed from `prflow.go`) |
| SEC-13 | Fixed | Unreadable/invalid triage records and glob errors count as violations (fail closed) |
| SEC-14 | Fixed | `--app` and positional names validated against the spec's DNS-name rule |
| SEC-15 | Fixed | 0700/0600 under `.infra-pilot/runs`. Won't fix: `scan -o` output (`main.go:334, 337`) is an operator-chosen path outside the runs folder with no secrets |
| SEC-16 | Fixed | 16 MiB cap per stream with a truncation marker |
| SEC-17 | Fixed | `llm.PrintableText` on model text shown in diagnosis, self-heal and triage (root cause, evidence, approval summary) |
| SEC-18 | Fixed | Dedicated HTTP clients that refuse redirects, with timeouts |
| SEC-19 | Fixed | `grep … <<<` instead of pipes; redundant `.envrc` pattern removed (`.env*` covers it) |
| SEC-20 | Fixed | Script deleted (UNUSED-01) |
| SEC-21 | Fixed | Loose `restore-keys` and the lock-file bypass removed from CI |
| SEC-22 | Fixed | Non-integer `max_tokens`/`n` rejected with 400; `n > 1` rejected |
| OPS-01 | Fixed | 14 entries renewed to 2027-03-31 with a dated note; config test updated |
| OPS-02 | Fixed | Broad false-positive entries scoped to library resources (Checkov `module.*` and the library's Trivy address forms); 239 past findings replayed with none newly rejected; `custom_*` resources rejected. AWS-0178 has an approved date but no scope (a config test queries it without a resource) |
| OPS-03 | Fixed | cs-academy-v2 entry removed |
| OPS-04, OPS-05 | Fixed | `deletion_protection` defaults to true (RDS, DynamoDB, GKE, Cloud Run); RDS final snapshot follows deletion protection unless set explicitly (so approved dev destroys take no snapshot); App Runner private by default; committed roots set their old values explicitly; module tests added |
| OPS-06 | Won't fix now | Moving Week 2 state to S3 needs AWS access; the owner's no-spend rule applies |
| DEP-01 | Fixed | Go 1.27.5; govulncheck: no vulnerabilities |
| DEP-02 | Fixed | Scanner fixtures excluded from `make security` trivy with a reason; trivy: 0 outside fixtures |
| QUAL-01, 02, 03 | Fixed | Approval record failure stops the apply/fault; log-open fallback; write failures warn (`saveOrWarn`) |
| QUAL-04 | Fixed | One `execx.AWS` helper; 7 callers migrated with their exact timeouts, JSON and retry behaviour |
| QUAL-05 | Fixed | `(*Triage).run`, `evalCmd`, `(*Spec).Validate`, `(*Runbook).Validate` split into stages and helpers; help output and 140 validation cases compared before and after |
| QUAL-09 | Fixed | `triage.InjectFault` and `eval.RunSwap` hold the logic; the commands are thin wrappers |
| PERF-10 | Fixed | Evidence calls run with a limit of 4; `evidence.md` byte-identical to the sequential version on all 32 fixtures (`actions.log` lines may now interleave) |
| QUAL-06 | Fixed | Shared `term.FirstLine`/`Clip` helpers (the pipeline summary helper is kept: it differs in behaviour) |
| QUAL-12 | Deferred | Python HTTP client consolidation; low value |
| PERF-08 | Fixed | In-memory key index with incremental reads; optional rotation past 64 MiB (keeps the newest 50,000 events) |
| UNUSED-03 | Fixed | Expired risk entries are warned about in plan, deploy and destroy; unused `LLMRetries` removed |
| QUAL-07, 08, 10, 11 | Fixed | Rune-safe truncation; named constants; `runbooksCmd` moved; staticcheck `-checks all` now 0 findings |
| QUAL-13 | Won't fix | 13 gosec items remain, all reviewed: G101 are redaction test samples; G703/G304/G301 are operator-controlled paths or Terraform cache directories |
| PERF-01 to PERF-07 | Fixed | Unique run dirs (`fsutil.MkdirUnique`); atomic writes (`fsutil.WriteAtomic`); per-app lock; ctx-aware retry sleeps; chunked hashing; single model layer; non-retrying benchmark client |
| PERF-09 | Won't fix now | A default `keep` would delete local run history automatically |
| PERF-11, 12, 13 | Fixed | Context timeouts; Ctrl+C exits final-runs; script traps and `cd … \|\| exit 1` |
| GIT-01, GIT-02 | Fixed | `.gitignore` extended; generated Lambda packages untracked (files kept on disk; generated Dockerfiles stay tracked) |
| GIT-03 | Fixed | 18 worktrees removed; old branches and tag deleted after a verified backup bundle outside the repository; 4 `errored.tfstate` files deleted |
| GIT-04 | Fixed | `make ci` and the CI validate job fail if `.github/workflows` and `ci/workflows` differ |
| DOC-01 to DOC-10 | Fixed | Env-var tables and full `.env.example`, changelog (HISTORY.md), counts, prerequisites, PROPOSAL historical, DECISIONS, SECURITY.md; GUARDRAILS.md lists the new hook blocks |
| UNUSED-01 | Fixed | `scripts/e2e-aws.sh` deleted |
| UNUSED-02 | Won't fix | `scripts/sync-skills.sh` kept (manual vault sync) |
| Account ID in pushed history | Won't fix | Owner accepted: an identifier, not a secret |
| ALB hostname in `bench-aws-human.json` | Fixed | Redacted; `bench.py` now redacts hosts |
| S-1, S-2 | Fixed | Files deleted (resources were destroyed on 3 Dec) |

### Verification (Phase 4, after all changes)

| Check | Result |
|---|---|
| gofmt / go vet | 0 files / clean |
| `go test -race ./...` | 30 packages, all pass |
| staticcheck (default) / `-checks all` | clean / 0 findings (was 5) |
| govulncheck | No vulnerabilities found (was 4) |
| gosec | 13 (was 25), all reviewed (QUAL-13) |
| `make ci` (Terraform validate, Checkov, TFLint, Conftest) | pass |
| `make hook-test` | 211/211 (was 163) |
| `make final-runs-test` | 68/68 |
| `make llmops-test` | 146 passed (was 133) |
| `make eval-triage-verify` | byte-identical rebuild |
| shellcheck (`-S warning`) | clean |
| gitleaks (tracked and untracked, non-ignored files) | no leaks |
| trivy (vuln) | 0 outside scanner fixtures (was 10) |
