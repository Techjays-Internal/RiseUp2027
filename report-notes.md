# Week 1 report notes (DentalCare)

Collected by the coach from my journal, decisions and smoke picks. My words only. First name: Jeena.

## Decisions
- Week 1 on the real app, DentalCare. Tests live on my laptop.
- 3 critical journeys: login and dashboard access per role ("users must be able to access the application and their permitted features"); practice-to-practice referral ("referral management is a core healthcare workflow"); virtual evaluation ("it supports remote patient assessment and communication").
- Claude reads the start page to find the login: "It avoids assuming /login is the correct path."
- "Do not consider a URL change alone as proof of successful login."
- Saved login does not work: "B for now and I will ask at the same time." Each test logs in through the page first.
- Search Doctors list: "The QA environment contains no real data. I believe the provider list is made-up test data … I'll avoid using provider names in tests or reports."
- Picks: Patient pages plus "Doctor (Admin) signs in and opens the Referrals page, confirming the referral list or its empty state is visible." Why: "This gives the referral journey smoke coverage without creating or sending a referral."
- Removed 2 Patient picks "because those pages are not in the Patient menu"; "The practice-to-practice referral and virtual evaluation workflows should be tested from a Doctor or Practice Staff account."
- Left out: sending messages, uploads, changing patient information (writes data); full form validation, detailed search/filter combinations and report downloads ("not the first 10-minute smoke pack").
- Write rules: "Create the referral only for my own QA test practice … If that practice is not available in the form, stop before submitting. Mark every new referral or virtual evaluation with a note starting with "AUTOTEST"."
- Creating a referral: the receiving practice "will update weekend only", so 2.2 checks the form and cancels for now.
- 2.3 row count: "I don't want to assume it is a bug. … Keep the test paused until the intended behavior is confirmed."
- Create Referral form test: "more likely an app/environment timing problem than a locator problem … record it as an intermittent failure and keep the test unchanged for now."
- After the break-it check: doctors "strengthen — check meaningful provider-card content without asserting provider names"; the other 5 "keep as is for today; note for later … when a safe test row is available."
- Doctor cards: "doctors who are not on DentalCare yet have no badge", so only clickable cards must show "Verified" or "Unclaimed profile".
- No API docs: "1–2 read-only UI journeys on DentalCare, because I don't have DentalCare API docs yet." Added the Virtual Evaluation page test.
- Flaky test: "doctors.spec.ts — most likely resource contention when 3 tests run at once. It loads 30 provider cards and a map."
- Healer changes: "Accept line 17 — wait. Accept line 56 — wait. Accept line 59 — wait."
- CI: "Level 1: GitHub Actions is confirmed, and the CI machine can access the QA environment. The developer handles the setup, so I can prepare the CI plan and workflow file for them to use."

## Tools and plugins used
- Claude Code (WORK window): wrote, ran and fixed the tests.
- Playwright, with the `playwright-test` browser tools.
- Playwright's planner, generator and healer agents.
- Playwright traces (to investigate failures).
- `npm run test:stability` (stability runs).
- The QA AI Coach (COACH window).
- GitHub Actions (workflow file prepared, not run yet).

## Prompts that worked
- "After successful login, verify that the Patient Dashboard is displayed with the Referrals, Virtual Evaluations, Virtual Recalls, and Progress Reports summary cards, along with the Activities section. Do not consider a URL change alone as proof of successful login."
- `Follow the prompt in @prompts/rest-of-tests.md`: "Before running either write test, list exactly what it will create, change, or send, and wait for my review and explicit approval."
- `Follow the prompt in @prompts/healer-doctors.md`: "Change locators and waits only. Never change an expected value. … Prove the fix by running this test with 3 tests at a time. Hand back every changed line and classify each change as a locator, a wait, or an expected value."

## What Claude got wrong
1. Login check. Before: the login step checked only that five texts were visible on the page. After: "The five text checks alone are not sufficient proof. Please verify that the four summary texts belong to the actual dashboard cards and that the Activities section is visible." Caught by reading Claude's hand back.
2. App map. Before: "No test accounts for them yet." After: "I do have test accounts for Doctor (Admin), Doctor (Practice Member), and Practice Staff. They are not configured in Playwright or explored yet." Caught by reading the map against what I know.
3. Referrals test. Before: it expected only the empty texts. After: "It should check for referral rows or the empty state, depending on the data." Caught by comparing the test lines with the plan.
4. Evaluation link. Before: Claude guessed the dialog "needs one more step" after Send. After: one Send shares the link at once. Caught by checking the action list and the new test before approving another run.
5. Doctor cards. Before: every provider card must have a badge (failed on 3 cards). After: only clickable cards (doctors on DentalCare) must show a badge. Caught from my knowledge of the app.

## Blockers and decisions
- Saved login does not open the Patient pages; direct links give 404. Asked the dev lead; each test logs in through the page.
- Write list: the dev lead (acting as DM) allowed creating referrals and virtual evaluations in QA with test accounts and synthetic data.
- The receiving test practice is not in the search until the weekend update; 2.2 checks the form and cancels.
- One row per patient in Awaiting Response, or a bug? To ask the dev lead.
- No DentalCare API docs yet; no API tests this week.
- No test mailbox; no email checks.
- Findings for the dev team: login fields have no accessible labels; Reason for Referral box has no accessible name; Submit enabled with no receiving doctor; the app was slow (29 seconds for one menu click).

## Numbers
- Stability, 1 at a time ×3: all smoke tests passed (write test skipped).
- Stability, 3 at a time ×3: all passed except `doctors.spec.ts`, 0 of 3 (healer added waits).
- Break-it check: 6 of 6 tests failed on a wrong value; doctors fix and Virtual Evaluation test also broken and restored.
- Evaluation links sent: 2, both to the Patient test account.
- CI: Level 1 (plan and workflow file).
