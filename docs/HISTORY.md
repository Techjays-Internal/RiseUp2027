# Changelog and commit history of `main`

This file is the project's changelog. It summarises the repository audit, lists every commit on `main`, then the pre-squash branch commits that committed results refer to.

The submission tool sends a snapshot of files without git history, so the history of the GitHub repository's `main` branch is listed here (oldest first; times are local, IST). The changes of 10 Dec are in the commit that adds this file.

## Repository audit (merged into `main` on 14 Dec 2026)

A repository audit, recorded in [`docs/audit/AUDIT_REPORT.md`](audit/AUDIT_REPORT.md), and the fixes for its
findings. Merged into `main` on 14 Dec 2026 (commits `bd1cf01` to `6e429b9` in the table below), followed by
the CI and developer-loop changes (`629bb99` to `972e850`) and the Dependabot updates (`3b3564a` to `d298db4`).

- Security hardening of the self-heal path and of the read-only triage investigation tools.
- AWS profile defaults: scripts and the LLMOps pipeline default to the `default` profile instead of `infra-pilot`; the SageMaker launcher refuses the `infra-pilot` profile and requires `EXPECTED_AWS_ACCOUNT`.
- Go toolchain updated to 1.27.5.
- `.gitignore` additions for local and generated files.
- Documentation: an environment-variable reference in the README and a complete `.env.example`, `SECURITY.md`, corrected test counts and prerequisites, ADR record references, and this changelog brought up to date.

## Commits on `main`

| Commit | Date | Message |
|---|---|---|
| `e88f194` | 2026-12-06 12:12 AM | Initial Commit - Infra Pilot Agent |
| `86a1076` | 2026-12-06 12:41 AM | Fix CI: cross-platform lock files, TFLint placeholders, dev risk entries, eval result |
| `773a4d8` | 2026-12-06 12:54 AM | Fix CI: dev risk entries for CI-only Checkov findings |
| `42adc2d` | 2026-12-08 02:29 PM | Week 3 - LLM triage, runbooks, alarms and incident drill |
| `7f6cc7d` | 2026-12-08 02:30 PM | Week 2 - LLMOps fine-tuning pipeline, hosted comparison and dashboard |
| `e768681` | 2026-12-08 05:11 PM | Week 2 - live AWS run results, cost analysis and dashboard fix |
| `266760c` | 2026-12-08 05:11 PM | Vendor the llm-gateway-demo stack source into the repo (no model file) |
| `150a12d` | 2026-12-08 06:55 PM | Week 1+2 - security hardening, CI, reproducibility, LLMOps release gate, registry and canary |
| `1d9569a` | 2026-12-08 07:12 PM | Submission guide, project-only CLAUDE.md and fresh-machine test target |
| `430d63c` | 2026-12-08 07:29 PM | Approval records, frontier-class hosted comparison, consistent latency and evidence notes |
| `9f9ed7f` | 2026-12-08 07:41 PM | Revoke standing delegations, expiring register, run-2 plan review, honest comparison notes, offline module tests |
| `71f9fc8` | 2026-12-09 10:50 AM | Keep committed module lock files in snapshots; offline module test target uses the provider cache |
| `c88483f` | 2026-12-09 10:59 AM | Cost at every measured load level, precise FiQA and approval statements, run-1 results moved to their own folder |
| `885f851` | 2026-12-09 11:05 AM | Quality table without mixed latency, cost paired with measured latency, exact submission wording |
| `11528c5` | 2026-12-11 02:42 PM | Week 2 final: human-approved live runs, BOS and Irona single click, context-aware target selection, Gemini comparison, grader fixes |
| `55c6d48` | 2026-12-11 02:50 PM | CI: Linux checksums for the compose-host lock file; Irona staging exception visible to CI's dev-mode check |
| `ac1afe8` | 2026-12-11 02:56 PM | CI evidence for the final Week 2 commit (55c6d48: 5 workflows, 8 jobs passed) |
| `9375b91` | 2026-12-11 02:59 PM | Submission links point at the identical CI workflow copies in ci/workflows |
| `fbdbbc2` | 2026-12-14 02:16 PM | Week 3 AgenticOps: incident-triage agent, guardrails, evals and owner final runs |
| `9df3e11` | 2026-12-14 02:50 PM | Week 3 final-run evidence: drills, bench matrix, cold start, CI record |
| `849aa8e` | 2026-12-14 03:02 PM | Owner review and sign-off of the Week 3 final runs |
| `bd1cf01` | 2026-12-14 03:18 PM | Audit report: findings, secrets, structure, packages and plan (Phase 2, no code changes) |
| `218dfbf` | 2026-12-14 03:55 PM | Go 1.27.5: fix 4 reachable standard-library vulnerabilities (DEP-01) |
| `bdec885` | 2026-12-14 03:55 PM | Fail closed and harden clients: guardrail records, PR comment approval, HTTP, exec output (SEC-12, SEC-13, SEC-16, SEC-17, SEC-18) |
| `56b0ed8` | 2026-12-14 03:55 PM | Reliability: atomic record writes, unique run dirs, per-app lock, cancellable waits (PERF-01 to PERF-04, QUAL-01 to QUAL-03, QUAL-07, QUAL-08, QUAL-10, QUAL-11, SEC-14, SEC-15) |
| `149d2e3` | 2026-12-14 03:55 PM | Triage read tools: stop env values and other namespaces reaching the model (SEC-04, SEC-05, SEC-11) |
| `ca0bde1` | 2026-12-14 03:55 PM | Self-heal: auto-approve fixes only in dev and only for safe changes (SEC-01) |
| `5de3609` | 2026-12-14 03:55 PM | LLMOps and serving stack hardening (SEC-02, SEC-03, SEC-07, SEC-10, SEC-22, PERF-05 to PERF-07) |
| `8744e39` | 2026-12-14 03:55 PM | Agent guard hook: block secret, credential and env reads and cold-start changes (SEC-06, SEC-19) |
| `818d474` | 2026-12-14 03:55 PM | Scripts: remove unused e2e-aws.sh, safer traps, skip scanner fixtures in trivy (UNUSED-01, PERF-12, PERF-13, DEP-02) |
| `96d81ee` | 2026-12-14 03:55 PM | Risk register: renew 14 dev entries to 2027-03-31 for the bootcamp review period (OPS-01) |
| `b4cda8c` | 2026-12-14 03:55 PM | Repository hygiene: wider .gitignore, stop tracking generated Lambda packages (GIT-01, GIT-02) |
| `9d24ae8` | 2026-12-14 03:55 PM | Docs: env-var reference, changelog, security policy, corrected counts, audit status (DOC-01 to DOC-10) |
| `acbaab4` | 2026-12-14 04:35 PM | One aws CLI helper and shared text helpers (QUAL-04, QUAL-06) |
| `703c2e4` | 2026-12-14 04:35 PM | Triage: collect evidence in parallel, split run into stages, move fault injection into the package (PERF-10, QUAL-05, QUAL-09) |
| `a1064be` | 2026-12-14 04:35 PM | Eval command and validators split; swap orchestration moved to internal/eval (QUAL-05, QUAL-09) |
| `b529bc5` | 2026-12-14 04:35 PM | Memory key index and optional rotation; expired-risk warning; remove unused LLMRetries (PERF-08, UNUSED-03) |
| `aaf59ec` | 2026-12-14 04:35 PM | Module defaults: deletion protection on, private App Runner, RDS snapshot follows protection (OPS-04, OPS-05) |
| `198174f` | 2026-12-14 04:35 PM | Risk register: scope false positives to library resources, remove internal-app entry (OPS-02, OPS-03) |
| `ab9348b` | 2026-12-14 04:35 PM | Supply chain and gateway: hash-locked installs, pinned emulator digests, localhost gateway with CORS limits (SEC-03, SEC-08, SEC-09) |
| `8d03d82` | 2026-12-14 04:35 PM | CI: exact provider cache keys, locked test install, workflow mirror check (SEC-21, SEC-09, GIT-04) |
| `09c0832` | 2026-12-14 04:35 PM | Docs: measured bench and cold start in SUBMISSION, audit status for deferred items |
| `6e429b9` | 2026-12-14 05:29 PM | Memory rotation tests: assert the guarantees, not a size-dependent count |
| `629bb99` | 2026-12-14 07:18 PM | Triage: withhold aws_read output that is not exactly one JSON document |
| `8e0beec` | 2026-12-14 07:18 PM | Triage: deterministic actions.log under parallel evidence collection |
| `df29d2e` | 2026-12-14 07:18 PM | Fuzz targets: app names, spec and runbook parsing, guardrail bounds, secret redaction |
| `ff59648` | 2026-12-14 07:18 PM | Optional moto integration test for CloudWatch alarm reads (build tag moto, loopback endpoint only) |
| `c93975c` | 2026-12-14 07:18 PM | Terraform CI scripts: optional directory list and changed-directory helper |
| `bb5bd8d` | 2026-12-14 07:18 PM | Developer loop: make check, coverage ratchet, stripped release build, pre-commit hooks |
| `33bac63` | 2026-12-14 07:18 PM | CI: concurrency, path-aware jobs with gates, split Go jobs and caches, uv, nightly race and fuzz, Dependabot |
| `7cebc4a` | 2026-12-14 07:18 PM | Docker build contexts: exclude repository noise from the gateway and test-fixture images |
| `972e850` | 2026-12-14 07:18 PM | HISTORY: engineering metrics before the CI changes (repo, binary, image sizes, CI wall times) |
| `3b3564a` | 2026-12-14 07:43 PM | Bump the gomod group with 3 updates (#2) |
| `f6522eb` | 2026-12-14 07:49 PM | Bump the github-actions group with 6 updates (#1) |
| `bdeaefe` | 2026-12-14 07:52 PM | Bump the terraform group across 13 directories with 1 update (#4) |
| `d298db4` | 2026-12-14 08:00 PM | Dependabot: upgrade pip major versions by hand |
| `a6019f1` | 2026-12-14 08:40 PM | Approval gate: risk floor per action, re-check after approval, grant required on every target |
| `5b93b98` | 2026-12-14 08:40 PM | Triage root cause: list out-of-window revisions, flag partial failures; no-evidence ablation |
| `4a79f7e` | 2026-12-14 08:40 PM | Generated roots take region from a variable; backend config gets it at init |
| `5c287e9` | 2026-12-14 08:40 PM | CI scripts accept the submission snapshot; skill examples validated; second worked example (ECS + RDS) |
| `58ada74` | 2026-12-14 08:40 PM | Docs: CI history, reuse guide and triage read-only policy, staging records, blocked deploy example, accurate counts and run provenance |

The five commits above were made on the local branch `w3-98` and merged into `main` on 16 Dec 2026, together
with the commit that adds the final eval results: model-swap matrix v4
(`evals/results/triage-swap-20261216-v4.md`) and the held-out re-run
(`evals/results/triage-heldout-swap-20261216.md`), both run on `58ada74`, plus the held-out command fix
(the main-suite judge calibration is skipped when `--fixtures` is given).

| `6191dd1` | 2026-12-16 06:37 PM | Final eval v4 and held-out re-run on 58ada74; held-out command skips main-suite calibration |
| `4618af2` | 2026-12-16 07:10 PM | CI record for 6191dd1: all 5 workflows passed |
| `fb1d61b` | 2026-12-17 11:11 AM | Approval gate, guardrail ceilings, eval integrity and Codex adapter (round-2/3 grading fixes) |

`fb1d61b` holds the fixes from two rounds of practice grading on a submission-like snapshot; the commit after it
adds the Codex rows (v4 and held-out, run on `58ada74` plus the provider change in `fb1d61b`), the re-scored and
re-generated matrices, and the documentation of both.

## Branch commits that produced results (squashed into `fbdbbc2`)

The Week 3 work was done on a branch between 11 and 14 Dec and squashed into the single commit `fbdbbc2`
(14 Dec 2026, 2:16 PM) before it reached `main`. Several committed results record the branch commit they ran
on. Those commits are not on any branch of the GitHub repository; they remain in the original local clone
(`git show <commit>`). Times are local (IST).

| Commit | Date | Branch commit message | Results recorded with this commit |
|---|---|---|---|
| `8b9b5b5` | 2026-12-11 12:42 PM | Compose host: only stack-level secrets in the shared .env (DOCKER_HOST bug); destroy lifts EC2 termination protection; staging corrections; owned register entries | `evals/results/20261211-cases-k3.md` |
| `3479e03` | 2026-12-11 01:17 PM | ec2-compose-host: outbound limited to TCP 443/80 (CKV_AWS_382), test | `evals/results/20261211-all-k1.md` (the release-gate result named in `evals/results/LATEST`) |
| `7d7838d` | 2026-12-12 12:54 AM | Merge main (incidents 13-16, alarm/deploy evidence, escalation) into w3-evals | model-swap matrix v1, `evals/results/triage-swap-20261212-v1.md` |
| `8297592` | 2026-12-12 01:25 AM | Triage proposal schema: only decision fields required, facts stand in for evidence, no-evidence answers fail closed; prompt: facts must be visible in the evidence, sustained outage vs bad revision; v1 matrix kept as before | model-swap matrix v2, Claude and weakened rows, `evals/results/triage-swap-20261212-v2.md` |
| `86e71b7` | 2026-12-12 09:35 PM | Model swap: no-tools ablation row (same model and effort), provider-error runs invalidate a matrix; v2 matrix after the schema and prompt changes | model-swap matrix v2, Bedrock and no-tools rows (same report) |
| `8bc5c78` | 2026-12-12 09:44 PM | Model-swap report: record the code SHA per row and say so when rows ran on different code | held-out set, `evals/results/triage-heldout-swap-20261212.md` |
| `dc1f9ab` | 2026-12-12 10:20 PM | Merge hard tool-dependent triage incidents 22-27 | model-swap matrix v3 (27 incidents), `evals/results/triage-swap-20261213-v3.md` |
| `6ceb2c7` | 2026-12-13 08:52 PM | Merge practice-grade-2 fixes: drill evidence linked, stale numbers, function-name references, hook hardening, masking | 14 Dec bench matrix and model cold start (`llmops/results/bench-matrix-aws-matrix.json`, `cold-start-model-aws.json`; both record `git_dirty: true`) |

The gateway cold start (`llmops/results/cold-start-gateway-aws.json`) records `fbdbbc2` with `git_dirty: true`.

## Engineering metrics (14 Dec 2026, post-audit)

Measured on branch `post-audit-improvements` (Apple Silicon laptop, Go 1.27.5, Terraform from Homebrew). The
"after" columns were measured on 16 Dec 2026: CI from GitHub Actions push runs on `main` after the CI changes
(`33bac63`); local loops and binary size on the Week 3 final code with the round-2 grading fixes, same laptop. The
cold-cache `make check` is slower than before because the test suite grew (fixes and their tests); the warm loop is
unchanged.

### CI wall time per workflow

Baseline: median of recent green runs on `main` ([CI-RUNS.md](ci/CI-RUNS.md)).
After: push runs on `main` for `d298db4`, `6191dd1` and `4618af2` (14-16 Dec, from the GitHub Actions API, first job
queued to last job finished). go is faster because lint and tests now run as parallel jobs (before: one serial
lint-test job), and on `main` the tests run once, under `-race`. terraform is **slower**: since `5c287e9` it also validates the skill examples (more
roots), and its validate job dominates; the path-aware split saves time on pull requests and branch pushes that do
not touch Terraform, which these `main` pushes do not show.

| Workflow | Before (s) | After (s) |
|---|---|---|
| go | 308–360 | 116–200 |
| terraform | 295–394 | 418–569 |
| llmops | 52–53 | 42–46 |
| evals | 37–40 | 48–63 |
| secrets | 16–18 | 15–20 |

### Local loops

| Measure | Value | After |
|---|---|---|
| `make check` (serial, cold test cache) | 14.6 s (20.6 s with the new fuzz seed tests) | 17.4 s |
| `make -j6 check` (cold test cache) | 7.7 s | 10.6 s |
| `make -j6 check` (warm test cache) | 4.4 s | 4.4 s |
| `make ci` (validate 64 roots + policy, full) | 284 s | 185 s (warm provider cache; more roots since `5c287e9`) |
| `scripts/ci-validate.sh` on 3 listed directories | 6.9 s | 5.8 s |
| `scripts/ci-policy.sh` on 2 listed roots | 10.5 s | 12.5 s |
| `make coverage-check` | 16.7 s | 12.2 s |
| Go statement coverage, macOS (`make coverage-check`) | 71.7 % | 72.6 % (the nightly Linux job measures about 0.5 points lower: 71.2 % on `4618af2`; the baseline file now holds the Linux value) |

### Binary size (`cmd/infra-pilot`, darwin/arm64)

| Build | Size | After |
|---|---|---|
| `make build` (dev, unstripped) | 61.2 MB (58.4 MiB) | 61.4 MB (58.6 MiB), 16 Dec |
| `make release-build` (CGO off, `-trimpath -s -w`) | 41.7 MB (39.8 MiB), −32 % | 41.8 MB (39.9 MiB), −32 %, 16 Dec |

### Repository size

`git count-objects -vH`: 1 pack, 4.86 MiB packed (3,353 objects), 972 KiB loose (165 objects), no garbage;
47 commits, 1,533 tracked files. The model weights (`model.gguf`, 986 MB) are not in git.

20 largest blobs in history (KiB): `docs/runs/week3-drills-20261212/destroy/review.html` 523 ·
`docs/runs/week3-drills-20261212/deploy-a/review.html` 373 ·
`docs/runs/week3-drills-20261212/drill-1-model-down/redeploy-1-blocked-redraft/review.html` 307 ·
`evals/results/triage-swap-20261213-v3/claude-haiku-5-5.json` 297 ·
`stacks/llm-gateway-demo/gateway/requirements.lock.txt` 276 ·
`evals/results/triage-swap-20261213-v3/weakened-claude-haiku-5-5.json` 259 ·
`llmops/results/gemini-3.8-flash-fiqa-0shot.json` 248 · `docs/examples/blocked-plan/plan.json` 243 ·
`docs/examples/blocked-plan/baseline-plan.json` 242 ·
`evals/results/triage-swap-20261212-v1/weakened-claude-haiku-5-5.json` 235 ·
`docs/runs/week3-drills-20261212/destroy/terraform.log` 224 ·
`evals/results/triage-swap-20261212-v1/claude-haiku-5-5.json` 218 · `llmops/results/deepseek-v3.2-fiqa-0shot.json` 218 ·
`llmops/results/nova-micro-fiqa-0shot.json` 218 · `llmops/results/nova-pro-fiqa-0shot.json` 218 ·
`llmops/results/mistral-large-3-fiqa-0shot.json` 217 · `llmops/results/qwen3-32b-fiqa-0shot.json` 217 ·
`evals/results/triage-swap-20261212-v2/claude-haiku-5-5.json` 217 ·
`evals/results/triage-swap-20261213-v3/claude-opus-5-5.json` 203 ·
`evals/results/triage-swap-20261213-v3/notools-claude-opus-5-5.json` 186.
No blob exceeds 0.6 MB; history rewriting is not needed.

### Container images (local `docker image ls`, uncompressed)

| Image | Size | After |
|---|---|---|
| `llm-gateway-demo/model` (llama.cpp server + Q4_K_M GGUF), latest build | 5.13 GB | not rebuilt (image deleted in the 15 Dec disk cleanup) |
| `llm-gateway-demo/model`, earlier local build | 3.18 GB | — |
| `llm-gateway-demo/gateway` (LiteLLM) | 1.42 GB | not rebuilt (deleted in the 15 Dec cleanup) |
| `irona/web` (generated deployment) | 1.47 GB | not rebuilt (deleted in the 15 Dec cleanup) |
