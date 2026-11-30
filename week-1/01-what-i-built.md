# Week 1 submission: Wink QA automation

**Tester:** Ramya · **Project (code name):** Wink · **Environment:** Dev web app only (never STG or Production) · **Date:** 4 Dec 2026

## 1. Our automation before the bootcamp

- **Web regression suite (Playwright):** 64 UI tests and 38 API tests in my QA repository, with a GitHub Actions workflow: the API suite runs on every push and on demand, the UI suite on demand.
- **Mobile regression suite:** Patrol (Android) plus Maestro flows for the installed build.

## 2. Built in the bootcamp (week 1)

A **separate smoke pack** for the Dev web app, kept apart from the regression packs:

- 2 UI tests and 6 API tests (login, profile, contacts, credits, cross-account, introspection).
- A CI plan and a real GitHub Actions run on branch QA/Bootcamp (**CI level 2**).

| Result | Value |
|---|---|
| Smoke tests | 6 passed, 2 failed on real findings (Allow-share defect, introspection on) |
| Break-it check | 5 of 6 API tests went red with a wrong value (introspection was already red) |
| Stability | 0 flaky in 2 rounds on my laptop; 1 flaky step seen in CI (title box), fix in progress |
| Healer agent | 0 lines changed: it reported the bug instead of hiding it |
| CI run | 10 passed, 2 failed on the known findings (incl. set-up steps); no traces or tokens in the report |

## 3. What I improved in our main suite with the bootcamp lessons

1. **Login:** India is picked through the Search box, not by scrolling; a +91 check on the Send code request proves the right country.
2. **Stronger security tests:** each cross-account test has a control half (my own account must get data), so a dead server cannot pass.
3. **New API tests:** create, read, change and delete a Recipient contact with clean-up, plus a pass/fail learning example.
4. **Skips are visible:** every skipped test is listed with its reason; a skipped key test fails the run.
5. **Fault practice (F1 to F5):** server answers broken on purpose to prove the tests catch them. Found 1 weak spot (list contents) to improve.
6. **Stability script:** each test runs 3 times in a row with a verdict per test. High/Medium defects are reported only after 3 of 3 fails and the same issue on a second account.
7. **Evidence safety:** login tokens and the Dev code are scrubbed from traces; CI keeps no traces or video.
8. **Faster API runs:** in parallel, 42 seconds instead of 1.5 minutes.
9. **Playwright test agents** (planner, generator, healer) set up with our rules; the healer may change locators and waits only.

## 4. What worked, and what I would warn about

- **Reuse:** "status alone is never enough"; the healer's clear limit; counting results against the tests I asked for.
- **Warn:** a green job can hide a red test step; a break-it on a red test proves nothing; traces hold login tokens.

## 5. Next steps

Report the Allow-share defect to dev with the marked screenshot; fix the CI title-box step and rerun it in CI; move the workflow file to main so the Run workflow button appears.

## Documents in this PDF

1. This summary
2. Week 1 report (report.html)
3. CI plan (CI-PLAN.md)
