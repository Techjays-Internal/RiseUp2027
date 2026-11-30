# CI evidence

`.github/workflows/ci.yml` runs on every pull request and every push to `main`, with no cloud credentials:

1. `terraform fmt -check`
2. `policies/guard.py`
3. static checkov (built-in + BOS checks)
4. `policies/tests/run.sh`, the negative tests
5. `scripts/check.sh`: validate, terraform test, offline plans

It uploads `evidence/checks/`, `evidence/plans/` and `evidence/policy/` as the `ci-evidence` artifact. These are the
same steps as `make validate`, and the same files as the ones committed here.

`.github/workflows/deploy.yml` (manual, `workflow_dispatch`) runs plan, approval and apply through GitHub OIDC:
- The plan job publishes the plan file, its SHA-256, and the review and cost estimate as the job summary.
- The apply job runs in the GitHub environment `bos-<env>`. Its required reviewer is the approval, and the job
  applies the plan file only if its SHA-256 matches.

**Status (3 Dec 2026):** there's no shared or private GitHub repository for this project yet, so neither workflow has
run on GitHub. The CI steps have run locally (`make validate`), and the results are in `../checks/`. When the project
is pushed to a private repository, link the first green CI run here.
