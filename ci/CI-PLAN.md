# CI plan: Conduit smoke tests

Date: 3 Dec 2026
Level reached: **CI level 1 (plan).** The workflow file is written. It is not in the repository yet and it has not run.

## What runs

- Workflow file: `ci/github-actions/smoke.yml`
- Tests: every test in `tests/` with `npx playwright test`:
  - UI: member login, Global Feed, article details and comments, pagination, member access restriction (member session)
  - UI: moderator access, `tests/ui/moderation.role2.spec.ts` (moderator session)
  - API: invalid token returns 401, tags, articles, moderation reports with a member token returns 403
- The tests only read. The only thing they send is a login for the member and the moderator.
- Steps: install (`npm ci`), check the files for secrets (`npm run check-secrets`), install the browser, run the tests, keep `last-run/results.json`.
- Non-blocking: `continue-on-error: true`. A red run does not stop anyone's work.

## Plan

| Item | Answer |
|---|---|
| CI tool | GitHub Actions is used as a starting template only. Confirmed tool: **Not known yet, asked DevOps on 30 Nov.** |
| Test environment the CI uses | **Not known yet, asked DevOps on 30 Nov.** (The tests now run against the test environment on the laptop, `http://127.0.0.1:4310`.) |
| Network / VPN access from CI to the test environment | **Not known yet, asked DevOps on 30 Nov.** |
| Trigger | Push to the branch `qa/smoke-tests`, or a run started by hand (`workflow_dispatch`). |
| Blocking or not | Non-blocking at first (`continue-on-error: true`). |
| Repository and folder of the smoke tests | **Not known yet, asked DevOps on 30 Nov.** (The smoke test folder is not in a git repository yet.) |
| Where the secrets are stored | **Not known yet, asked DevOps on 30 Nov.** |
| Who adds the secrets | **Not known yet, asked DevOps on 30 Nov.** |
| Approver of the workflow | **Not known yet, asked DevOps on 30 Nov.** |
| Where the results go | The workflow keeps `last-run/results.json` as a build artifact for 7 days. Where the team wants to see the results: **Not known yet, asked DevOps on 30 Nov.** |

## Secret names (names only, never values)

Needed:

| Name | What it is for |
|---|---|
| `BASE_URL` | Address of the test environment |
| `TEST_USER` | Member test account (login) |
| `TEST_PASSWORD` | Member test account password |
| `TEST_USER_2` | Moderator test account (login), for the moderator test |
| `TEST_PASSWORD_2` | Moderator test account password |

Only if the CI test environment turns on two-step login or the captcha (both are off on the laptop test environment on 3 Dec 2026):

| Name | What it is for |
|---|---|
| `TEST_TOTP_SECRET` | 6-digit login code for the member account |
| `TEST_TOTP_SECRET_2` | 6-digit login code for the moderator account |
| `CAPTCHA_TEST_KEY` | Test key that skips the captcha |

Who adds them: **Not known yet, asked DevOps on 30 Nov.**

## What blocks the next level (level 2: the workflow runs in CI)

All of these are waiting for DevOps (asked on 30 Nov):

1. Confirm the CI tool.
2. Name the test environment that CI can reach, and say if it needs a VPN.
3. Say where the secrets are stored and who adds them.
4. Name the approver of the workflow.
5. Say where the results should go.
6. Name the repository and folder for the smoke tests, so the file can be copied to `.github/workflows/smoke.yml` on `qa/smoke-tests`.

Nothing is committed or pushed.
