# Report notes: week 1 (Nova)

My words, taken from my journal, my decisions and my smoke picks. The report is built from this file.
Project code name: Nova. Environment: Dev only. Roles only, no names.

## About Nova
AI-powered opportunity screening web app: reads bid invitation emails, extracts project details, finds duplicates, classifies opportunities, recommends Go/No-go; users review and send qualified ones to an ERP system.
Tested with one role: the shared QA test account (Administrator view), Microsoft SSO.

## My 3 journeys (W1D1)
- Email intake and classification: "important bid invitations may be missed".
- New opportunity screening: "users may make incorrect bidding decisions".
- Existing opportunity updates: "users may miss important project changes or bid deadlines".

## Decisions
- Week 1 on Nova; tests on my laptop first, a separate private QA repository later: "There is no requirement to merge the automation scripts with the application source code."
- Dev only: "Staging has restrictions on sending and processing test emails due to real-time business email usage."
- Smoke test uses the page text, and the PRD gap is reported: "Since smoke testing focuses on critical application functionality, I will use the current UI text for the smoke test."
- Real data on Dev: "Our Week 1 approach is to use only synthetic records created by QA and execute Playwright tests locally in Dev without exposing real data, browser snapshots, screenshots, API responses, logs or traces to Claude."
- The test account is an Administrator: "our smoke tests must remain read-only, use only synthetic records and avoid exposing confidential data to claude or modifying any existing records."
- Nova, not Conduit, for the plan and the tests: "We can validate existing emails through local, read-only Playwright execution without replying, sending emails or modifying records."
- The failed test at /: "I manually verified the Dev base URL, and it opens the All mail page correctly. ... Further investigation is required before classifying it as an application defect."
- Side effects: "No, keep the business-data write list empty. Manual authentication and saved session reuse are permitted setup activities."
- Selectors: "Use the existing .wrow selector for record rows. ... Defer the date field, summary counters, sync status and pagination count assertions until their selectors are manually verified."
- Failures: "I will investigate the failed assertions before determining whether these are automation issues or application defects."
- UI journeys instead of API (no API docs, real data in API answers, SSO). Picks: "QA email details: Verify that a known synthetic email opens with the correct subject and email details, ensuring users can review the original invitation." and "QA project details: Verify extracted project information and screening reasons against confirmed synthetic expected values, ensuring users have accurate information for bidding decisions."
- Deadline: "December 29 at 2 PM PST is December 30 at 3:30 AM IST. Nova is correctly displaying the deadline in my local time zone, so this is an automation expected-value mismatch, not a deadline conversion defect." For CI: "configure Playwright with timezoneId: 'Asia/Kolkata'".
- New UI on Dev: "I will manually verify the updated UI and identify the changed selectors before updating the automation, without weakening the functional assertions." and "I will confirm the intended UI changes with Dev before updating the expected values and automation scripts."
- Verdicts: email detail and project detail "Improve": "Verify each extracted value within its corresponding field (project name, location, GC and deadline) using specific selectors to prevent false passes."
- Healer: "Accept – Locator correction." after my own run passed.
- CI: "Level 1 for this week. We will prepare the GitHub Actions workflow with a manual trigger in our separate QA repository and demonstrate local Nova smoke execution for Saturday's presentation. No changes to the development repository, deployment pipeline or client data. Unattended CI execution will be implemented once authentication and runner connectivity are resolved."
- CI revised to level 2 (discovery): "We can validate the GitHub Actions setup and test discovery now. Actual Nova smoke execution in CI will proceed only after runner connectivity and an approved unattended authentication method are confirmed."
- What goes into git: "Exclude app-map.md, prompts/, unnecessary specs/, application source code, PRD and confidential files. Push only what CI requires." and "Push the reviewed automation files without the two QA-R1 tests and keep their original expected values unchanged locally. I will seek approval from the Dev Lead and DM before uploading client-specific test content."
- Flaky tests: "Flaky tests should have a separate count because counting them as passed can hide intermittent issues." and "I prefer retries: 1 in CI and retries: 0 for local execution. This helps identify intermittent failures in CI while reporting flaky tests separately, without treating them as clean passes."

### My smoke picks (W1D2)
1. Verify authenticated application access. Why: users must be able to access Nova.
2. Verify Today page and category navigations. Why: users must be able to review daily work.
3. Verify synthetic email classification. Why: prevent missed bid opportunities.
4. Verify a known QA email in All mail. Why: ensure processed emails remain accessible.
5. Verify extracted bid details and screening reasons. Why: prevent incorrect bidding decisions.
6. Verify existing opportunity updates are correctly linked. Why: prevent missed deadlines and project changes.
7. Verify No-go list and rejection reasons. Why: prevent incorrect rejection of opportunities.
All read-only: they write nothing.

### What I left out
- Email sending: not on a write list.
- ERP updates: not on a write list.
- Duplicate handling: deferred, because it requires specific synthetic duplicate records and verified linking results.
- Search: deferred to the next automation phase, to prioritise core business journeys.
- Filters: deferred, because detailed filter combinations are better covered in regression testing.
- API automation: deferred; API documentation is unavailable, and the initial focus is UI smoke automation.

## Tools and plugins used
- Claude Code (WORK window): wrote and fixed the tests, the CI workflow and the CI plan.
- Playwright (`npx playwright test`): run by me on my laptop, against Dev.
- Claude's browser (MCP server `playwright-test`): W1D1 and W1D2 only; no browser for Claude from W1D3.
- The playwright-test-planner agent: the smoke plan (W1D2).
- The playwright-test-healer agent: one locator fix, code only (W1D4).
- Playwright Codegen: to read the deadline text by hand (W1D4).
- `npm run login:manual`: saved SSO session for laptop runs.
- `npm run test:stability`: stability runs (W1D4).
- `npm run check-secrets`: no passwords, tokens or keys in the files (W1D5).
- GitHub Actions: workflow with a manual trigger; discovery run #1 passed in the private QA repository (W1D5).
- Git: local repository, only reviewed files staged by name (W1D5).
- The QA AI Coach (COACH window).

## Prompts that worked
- "Expected Behaviour: Each category should dispay either a list of records or the appropriate empty state message if no records are available. A blank screen or error message should fail the test."
- "Rules: Read-only, maximum 15 pages, synthetic data only. Stop if data safety is uncertain. Never click Go, Pass, Send to Acumatica, Confirm match, Mark as done, Dismiss, Send email, Sync, Logout, Delete, Approve, Reject, Reset, Import or Save. Do not submit any form, open .env, modify records or change source code. I will review the map myself."
- "Also: 1. Use stable role and label locators with meaningful assertions; ask me for missing selectors instead of guessing. 2. Do not execute the tests yourself; provide the execution command, and I will run them locally and share sanitized results."
- "Temporarily change one asserted value in each of the six passing UI tests, such as a heading, column name, expected URL or exact text. Do not change timeouts, waits or navigation logic."
- "Use the Playwright Healer agent to fix tests/ui/qa-r1-email-detail.spec.ts. Change only locators or waits; never change expected values. If an expected value differs, report it as a possible defect. Open only /#card/3662, without sending emails, confirming rebids, updating ERP or modifying records. Do not execute the tests; I will run them locally. Return each changed line labelled as locator, wait or expected value."

## What Claude got wrong
- Records branch (W1D1). Before: with records, the test only checked the "All <count>" tab. After: it counts the real rows (up to 50, then the pager). How I caught it: "The line 61-62 were not executed because no records available ... it should validate the actual email count and not just a tab count."
- Error check (W1D1). Before: the test failed on the word "error" anywhere. After: it checks Nova's alert box and its own load-error messages. How I caught it: "Line 66 checks the word "error" anywhere on the page, the check should target actual application error messages."
- The planner added left-out scenarios (W1D2). Before: 9 scenarios, including search, filter and paging (2.3, 3.2 and 3.3). After: 6 scenarios. How I caught it: "I would remove the search, filter and pagination validation scenarios (2.3, 3.2 and 3.3) from specs/smoke-plan.md, as they are outside our agreed Week 1 scope."
- Navigation retry (W1D3). Before: Claude's fix opened the page a second time with no trace. After: every retry is logged in the terminal and the report. How I caught it: "the retry could hide an intermittent navigation defect."
- today-empty-state (W1D3). Before: with records, a wrong empty-state text would still pass (toBeHidden). After: with records, the row count must match the Needs you tab count. How I caught it: "Validate both empty and populated branches separately, without creating or modifying application data."

## Blockers and decisions
- CI login: Microsoft SSO with a passkey; asked the dev lead 30 Nov; no automation account this week. Saved session for laptop runs.
- Dev and Staging hold real business data (dev team, 2 Dec): synthetic QA records only, sanitised results only. DM approval of this approach still open.
- Today empty-state wording differs from the PRD: the test follows the page; the gap goes to the dev lead.
- The sign-in redirect dropped the part after # (cause of All mail at / and the Today address failures); fixed in a navigation helper (W1D3).
- New UI deployed on Dev (W1D4): 6 tests fail every time; waiting for Dev to confirm the changes before updating values, the smoke plan and the tests.
- CI answers (4 Dec): GitHub Actions in the separate QA repository, manual trigger. Approvals: dev lead (test scope), DevOps (environment and pipeline), QA repository administrator (repository access). Secrets in GitHub Actions Secrets, added by the QA repository administrator, none until an automation account exists. Results to the project chat space: counts and duration only. Still open: the app's own CI/CD tool, runner connectivity to Dev.

## Numbers (as my journal recorded them)
- W1D1: 1 smoke test, 2 runs, both passed.
- W1D2: app map 8 pages; smoke plan 6 scenarios; 2 new test files (3 tests); run: 2 passed, 1 failed.
- W1D3: 8 UI tests in 7 files. Runs (seed test included): 4 passed / 5 failed → 6 / 3 → 7 / 2 (6 UI tests passing). Break-it: 6 changed tests, 6 failed. today-empty-state broken once more: it failed.
- W1D4: 2 new UI tests (qa-r1-email-detail, qa-r1-project-detail), both passing. Stability (seed test included): one at a time 15 passed, 18 failed, 0 flaky; 3 at once 15 passed, 18 failed, 0 flaky (the 6 failing tests are the new UI). Break-it: 2 changed tests, 2 failed. Healer: 1 locator change, accepted; my run 1 passed.
- Break-it over the week: 8 tests changed, 8 failed.
- W1D5: GitHub Actions workflow (manual trigger, non-blocking) and ci/CI-PLAN.md; retries 1 in CI, 0 on my laptop; flaky counted separately. check-secrets clean.
- W1D5 CI: Level 2 (discovery). Pushed 19 reviewed files to a separate private QA repository on branch qa/smoke-tests (no source code, PRD, credentials, saved sessions, .env.example, app map, prompts, specs or the 2 QA-R1 tests). GitHub Actions run #1, manual trigger, mode discovery: passed. List step: "Total: 11 tests in 9 files" (this total includes the login set-up step and the seed test). The smoke job was skipped by design: it stays off until runner connectivity and an approved unattended login exist. The Nova tests were listed in CI, not run.
