# CI plan: smoke tests

Date: 3 December 2026
Workflow file: `.github/workflows/smoke.yml` (made from `ci/github-actions/smoke.yml`)

## What we have

| Item | Value |
|---|---|
| CI tool | GitHub Actions (my best guess: our company code is on GitHub). **Not confirmed yet.** |
| Test environment | Today: http://127.0.0.1:4310 (on my laptop). The CI address is **not known yet.** |
| Trigger | A push to the branch `qa/smoke-tests`, or a run by hand (Actions tab). **Not agreed yet.** |
| Blocking or not | Non-blocking (`continue-on-error: true`). A red run stops nobody's work. |
| Tests | 7 UI and 4 API smoke tests. All only read. Stable over repeat runs. |
| Result kept | `last-run/results.json` only, for 7 days. Traces and the HTML report are never uploaded. |

## Secret names (values never go in a file)

These go in the CI tool's secret store. On GitHub: Settings → Secrets and variables → Actions → repository secrets.

| Name | What it is |
|---|---|
| `BASE_URL` | The test environment address that CI can reach |
| `TEST_USER` | The member test account (smoke-member) |
| `TEST_PASSWORD` | The member's password |
| `TEST_USER_2` | The second role test account (smoke-moderator) |
| `TEST_PASSWORD_2` | The second role's password |

Who adds them: **not known yet** (see question 4).

`TEST_TOTP_SECRET`, `TEST_TOTP_SECRET_2` and `CAPTCHA_TEST_KEY` are left out: the test environment has the two-step
sign-in and the captcha switched off. If the CI environment has them on, these names must be added.

## Level

- **Level reached: 1 (the plan).** The workflow file and this plan exist on my laptop. Nothing is committed or pushed.
- **What blocks the next level (a run in CI):**
  - The CI tool is not confirmed (question 1).
  - CI cannot reach http://127.0.0.1:4310. We need a test environment address that CI can reach (question 3).
  - The secrets are not added yet (question 4).
  - The tests are not in the company repository yet; the approver is not named (question 5).

## Open questions

| # | Question | Who answers |
|---|---|---|
| 1 | Which CI tool do we use? Is GitHub Actions right? | DevOps |
| 2 | What should start a run: each deploy to the test environment, each push, or something else? | DevOps and dev lead |
| 3 | What is the test environment address for CI, and can CI reach it (for example, is a VPN needed)? Blocked by the backend deployment. | Dev lead |
| 4 | Where do the secrets live, and who adds them? | DevOps |
| 5 | Who approves the tests in the repository? | DM and dev lead |
| 6 | Where do the results go (for example a channel, an email or a report tool)? | DM |
