# CI run evidence

GitHub Actions results for the workflows in `.github/workflows/` of the GitHub repository (identical copies in
[`ci/workflows/`](../../ci/workflows/)), exported with `gh run list` / `gh run view` so the results can be checked
without access to the private repository. Times are UTC. This file is refreshed after each pushed change.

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
