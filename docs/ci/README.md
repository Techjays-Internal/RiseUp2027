# CI workflows (copy)

The live GitHub Actions workflows are in `.github/workflows/` (`ci.yml`: lint, unit and integration
tests on every push; `evals.yml`: the fast eval gate on PRs/pushes and full dev evals nightly).

This folder holds an identical copy so the CI setup is visible in the RiseUp submission snapshot:
the submission tool's GitHub App may not push files under `.github/workflows/`, so that folder is
left out of the snapshot when submitting.
