# CI plan: LifeWink smoke tests (Dev)

Written 4 Dec 2026. Workflow file: `ci/github-actions/lifewink-smoke.yml` (made from `ci/github-actions/smoke.yml`,
with the existing LifeWink QA workflow `project-context/existing-ci/web-tests.yml` as reference).

| Item | Decision |
|---|---|
| Tool | GitHub Actions, in the QA repository. The file goes to `.github/workflows/lifewink-smoke.yml` at the top of that repository. |
| Environment | LifeWink Dev: the web app and its APIs. Reachable from GitHub without VPN. Never STG, Beta or Production. |
| What starts a run | By hand (`workflow_dispatch`) after the developers post a Dev deploy in the team channel. Also on every push to the branch. |
| Branch and folder | Branch `QA/Bootcamp`, folder `bootcamp/smoke-tests`, in my QA repository (created 4 Dec; the DM's answer is still open). Each is set in one place in the file, marked `CHANGE HERE`. |
| Never two runs at once | Concurrency group `lifewink-dev-smoke`, `cancel-in-progress: false` (shared Dev data). |
| Blocking | Non-blocking at first (`continue-on-error: true`). |
| Node | 24 |
| Evidence | No traces and no video in CI. Uploaded: the HTML report (with failure screenshots) and `last-run/results.json`. |
| Where results go | The run's artifact in GitHub Actions: `smoke-report-<run id>`, kept 14 days. |

## Secrets and variables (names only)

| Name | Kind | Who adds it |
|---|---|---|
| `TEST_USER` | secret | Added by me in GitHub (4 Dec) |
| `TEST_PASSWORD` | secret | Added by me in GitHub (4 Dec) |
| `TEST_USER_2` | secret | Added by me in GitHub (4 Dec) |
| `TEST_PASSWORD_2` | secret | Added by me in GitHub (4 Dec) |
| `COGNITO_CLIENT_ID` | secret | Added by me in GitHub (4 Dec) |
| `BASE_URL` | repository variable (not a secret) | Added by me in GitHub (4 Dec) |

They go in Settings > Secrets and variables > Actions of the QA repository. No value is written in any file.

## Approvals

- The DM approves the branch (and the folder).
- The dev lead approves before the run ever blocks a deploy.

## Level reached and what blocks the next level

- **Reached: CI level 2, a first real run (4 Dec).** Branch `QA/Bootcamp` is in my QA repository (commit e2be832). I added the 5 secrets in GitHub, and `BASE_URL` was added as a repository variable.
  - First run 47361398785, started by the push: 10 passed, 2 failed (introspection and Allow-share, the 2 known findings), 0 skipped, 0 flaky, the same as my local rehearsal.
  - The 10 passed include the 2 login set-up steps and the 2 seed tests, so the smoke tests are 6 passed, 2 failed.
  - The job shows green because it is non-blocking (`continue-on-error`), but the test step is red.
  - Report checked: 0 trace or video files, 0 tokens, no Dev code.
- **Still open:** the DM's answer on the branch.
- **Next steps:**
  1. The workflow file goes to main so the Run workflow button appears.
  2. Do not run it at the same time as my main suite, because they share test accounts.
- **Before it may block a deploy:** the dev lead's approval.
