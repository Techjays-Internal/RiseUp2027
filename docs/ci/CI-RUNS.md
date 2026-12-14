# CI run evidence

GitHub Actions results for the workflows in `.github/workflows/` of the GitHub repository (identical copies in
[`ci/workflows/`](../../ci/workflows/)), exported with `gh run list` / `gh run view` so the results can be checked
without access to the private repository. Times are UTC. This file is refreshed after each pushed change.

## Commits on `main` after the Week 3 code (14–16 Dec 2026): audit, post-audit, dependency updates and final Week 3 fixes

Push runs of the 5 workflows (secrets, go, terraform, llmops, evals) for each commit, from the GitHub Actions API.

| Commit | What it contains | Result | Run IDs (evals · go · llmops · secrets · terraform) |
|---|---|---|---|
| `9d24ae8` | Repository audit, first batch | all 5 passed | 49266437029 · 49266437049 · 49266437195 · 49266436922 · 49266436920 |
| `09c0832` | Audit, deferred items | **go failed** (a memory-rotation test asserted a count that depends on timestamp length; fixed in `6e429b9`); other 4 passed | 49271794513 · 49271794701 · 49271794581 · 49271794593 · 49271794311 |
| `6e429b9` | Test fix (tag `audit-complete`) | all 5 passed | 49281147206 · 49281147143 · 49281147164 · 49281147267 · 49281147082 |
| `972e850` | Post-audit CI and test improvements | all 5 passed | 49301272995 · 49301273152 · 49301273357 · 49301273085 · 49301273064 |
| `d298db4` | Dependabot rule (after Dependabot PRs #1, #2, #4 merged) | all 5 passed | 49309693952 · 49309693780 · 49309694122 · 49309694050 · 49309694032 |
| `6191dd1` | Week 3 final fixes (`a6019f1`…`58ada74`) and eval v4 + held-out re-run, merged 16 Dec | all 5 passed (13:08–13:14 UTC; on `main` the go workflow runs the full suite as `go test -race` in its `race` job, so the plain `test` job is skipped by design) | 49803935330 · 49803935373 · 49803935383 · 49803935376 · 49803935476 |
| `4618af2` | CI record for `6191dd1` (docs only) | all 5 passed | 49810262085 · 49810262413 · 49810262140 · 49810262197 · 49810262229 |
| `74c2957` | Round-2/3 grading fixes (`fb1d61b`, pushed with it) and the Codex rows | **evals failed** (the held-out matrix JSON differed in a last decimal digit on Linux amd64 vs macOS arm64); other 4 passed | 49985833635 · 49985833305 · 49985833326 · 49985833327 · 49985833367 |
| `1b6df0f` | Typed approval works on a real terminal again; ICC rounded; doc numbers | **evals failed** (another decimal: `pass_rate_stddev` in v2); other 4 passed | 49988621991 · 49988622001 · 49988622012 · 49988621980 · 49988622006 |
| `39b460f` | Agent hook: round-3 bypasses closed | **evals failed** (same cause, fixed in the next commit); other 4 passed | 49988893892 · 49988894247 · 49988893878 · 49988894128 · 49988893996 |
| `5fe180b` | Matrix JSON rounds every decimal to 9 places (rebuilds identically on any CPU) | all 5 passed | 49989805713 · 49989805661 · 49989805848 · 49989805847 · 49989805648 |

## Commit `fbdbbc2` on `main` (14 Dec 2026, Week 3 code): 5 workflows, 8 jobs, all passed

| Workflow | Job | Result | Started | Finished |
|---|---|---|---|---|
| terraform | fmt | success | 08:46:44 | 08:46:55 |
| terraform | validate | success | 08:46:43 | 08:51:48 |
| terraform | policy (Conftest, Checkov with the risk register, TFLint) | success | 08:46:44 | 08:49:01 |
| terraform | test (mock-provider module tests) | success | 08:46:43 | 08:48:13 |
| llmops | lint-test | success | 08:46:43 | 08:47:59 |
| go | lint-test (gofmt, vet, test, staticcheck) | success | 08:46:44 | 08:49:59 |
| evals | gate (release gate on `LATEST` = `20261211-all-k1`) | success | 08:46:44 | 08:47:12 |
| secrets | gitleaks (history and working tree) | success | 08:46:43 | 08:46:51 |

Run IDs: terraform 49247396476 · llmops 49247396331 · go 49247396413 · evals 49247396332 · secrets 49247396428.

## Commit `55c6d48` on `main` (11 Dec 2026, final Week 2 code): 5 workflows, 8 jobs, all passed

| Workflow | Job | Result | Started | Finished |
|---|---|---|---|---|
| terraform | fmt | success | 09:20:44 | 09:20:52 |
| terraform | validate (every module, example and deployment root, incl. BOS and Irona) | success | 09:20:45 | 09:25:41 |
| terraform | policy (Conftest, Checkov with the risk register, TFLint) | success | 09:20:44 | 09:23:08 |
| terraform | test (mock-provider module tests, incl. ec2-compose-host and apprunner-service) | success | 09:20:44 | 09:22:19 |
| llmops | lint-test | success | 09:20:45 | 09:22:21 |
| go | lint-test (gofmt, vet, test, staticcheck) | success | 09:20:44 | 09:24:41 |
| evals | gate (release gate on `LATEST` = `20261211-all-k1`) | success | 09:20:44 | 09:21:08 |
| secrets | gitleaks (history and working tree, incl. the personal-email rule) | success | 09:20:44 | 09:20:54 |

Run IDs: terraform 48753186938 · llmops 48753186903 · go 48753187115 · evals 48753187024 · secrets 48753186928.
The commit before it (`11528c5`) failed the terraform workflow: one module lock file had only macOS checksums,
and a CI script change gave staging roots a different exception list. Both were fixed in `55c6d48`.

## Commit `885f851` on `main` (9 Dec 2026): 5 workflows, 8 jobs, all passed

| Workflow | Job | Result | Started | Finished | Steps (after checkout and tool setup) |
|---|---|---|---|---|---|
| terraform | fmt | success | 05:35:13 | 05:35:19 | `terraform fmt -check` |
| terraform | validate | success | 05:35:13 | 05:38:48 | `init -backend=false` + `validate` on every module, example and deployment root |
| terraform | policy | success | 05:35:13 | 05:37:16 | Conftest, Checkov 3.4.11 (custom checks, risk register) and TFLint, as the pipeline gates run them |
| terraform | test | success | 05:35:13 | 05:36:11 | `terraform test` on every mock-provider test file |
| llmops | lint-test | success | 05:35:13 | 05:36:41 | pinned dependencies, `ruff check`, `pytest` |
| go | lint-test | success | 05:35:13 | 05:39:11 | `gofmt -l` (empty), `go vet`, `go test`, staticcheck 2026.2.2 |
| evals | gate | success | 05:35:13 | 05:35:32 | eval scoring tests; release gate on the latest committed eval result |
| secrets | gitleaks | success | 05:35:13 | 05:35:22 | gitleaks 8.30.1 on the git history and the working tree |

Run IDs: terraform 48237134505 · llmops 48237134895 · go 48237134597 · evals 48237134477 · secrets 48237134613.

Reproduce locally: `make ci` (terraform), `make llmops-check`, `go vet ./... && go test ./...`,
`go run ./cmd/infra-pilot eval --check evals/results/$(cat evals/results/LATEST)`, `make lint`.
