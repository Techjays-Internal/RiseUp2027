# Report notes, week 1 (the tester's words, from the journal, decisions and picks)

Project code name: Wink. First name: Ramya. Environment: Dev only (web, Flutter). Never STG or Production.

## The app and the journeys (from app-profile.md)
- App: messages (video, photo, audio) for loved ones, delivered on a date or after a passing, plus an AI version of the user for chat and voice. Roles: Beloved, Recipient, Guardian, Steward, Recipient Trustee.
- Journey 1: a Beloved creates a Classic LifeWink. "It is the core product. If creating fails, nothing exists to deliver later."
- Journey 2: a Guardian reports the passing, and the LifeWinks are delivered. "This is the promise customers pay for."
- Journey 3: a Recipient opens a delivered LifeWink and uses the AI chat and voice. "It is the moment the family actually receives the value."
- Smoke scope: the read-only start of each journey. Creating, reporting a passing and AI runs write data or cost money.

## What I already had (existing-work.md)
- Web UI tests (64) and API tests (38) in the QA repository; a GitHub Actions workflow there: the API suite on every push to QA/Web-2026 and on demand; the UI suite only by hand; one suite per run; two runs never overlap (shared Dev data); traces and video off in CI, a scrub step only as a safety net.
- Mobile: a Patrol regression suite and Maestro flows.
- This week added: a separate bootcamp smoke pack (UI + API) and a bootcamp CI plan built the same way.

## Decisions (my words)
- "Smoke scope is the read-only start of each journey."
- Country step in the login: "use which works here, search right?" (the Search box, not 3 scrolls).
- Allow-share: "I verified it failed and checked its not the fault with the scripts but the expected result failed, confirmed."
- Credits check stays exact: "75 is not a balance… It is an admin setting, so if an admin changes it the test should fail, because the rule changed. Keep exact 75."
- Cross-account: "Do not check only the status, because the refusal also comes back as 200."
- Introspection: "Not from a LifeWink requirement. It is a security best practice… I report it as a security suggestion… I will ask the dev lead."
- Healer on the real red test: "This test is expected to stay red… Do not change what the test checks, and do not mark it fixme or skip."
- Evidence: saved without trace files, after a token check. In CI: "no traces or video (a trace holds the login token, a video can show the Dev code); failure screenshots and results.json only."
- CI: "Level 1 this week: GitHub Actions, the Dev app and APIs are reachable without VPN, and the workflow file is ready, but the QA/Bootcamp branch and the secret owner are still waiting on the DM, so nothing can run in the repository yet."
- Order of the week: Day 1, then Day 4 (API tests) and Day 5 (CI and report), because of a Monday release; Days 2 and 3 are still open.

## My API picks (api-picks.md)
1. Login: 200 and a token. "Every other call needs it."
2. Contacts: exactly my Recipient "QATestDaniel Grace". "A 200 with an empty list would be a real failure."
3. Credits: complementary_credit_recipient = 75. "A wrong number means people are charged or blocked wrongly."
4. Cross-account (error case): B asks for A's contacts: "Unauthorized" and no items, plus A's own token as a control. "One family must never see another family's data."

## Tools and plugins used (from all journal entries)
- Claude Code (WORK window): wrote, ran and changed the tests, on my requests.
- Playwright Test: UI tests and API tests (`request` calls to Cognito, GraphQL and REST).
- Claude's browser tools (playwright-test MCP: planner_setup_page, browser_snapshot): looked at the Dev pages before writing tests.
- The playwright-test-healer agent: ran on the Allow-share test; changed nothing and reported the bug.
- The stability script (`npm run test:stability`): every test 3 times one after another, then 3 times three at a time.
- Playwright HTML report and trace viewer; VS Code Playwright extension (Testing panel).
- The QA AI Coach (COACH window): steps, checks, my journal.
- GitHub Actions: the CI workflow file and plan (written, not run yet).

## Prompts that worked (quoted from the WORK window)
- "My prompt asked for the occasion buttons, but the test checks only "Birthday". Open the Create page in the browser, read the real occasion button names on the Dated tab, and list them for me first. Then check each one with toBeVisible. Do not invent names."
- From prompts/api-tests.md: "Check the status, the key fields and the error case. Status alone is never enough: the refusal in test 5 also comes back as 200."
- "Use the playwright-test-healer agent to fix the failing test in tests/ui/classic-allow-share.spec.ts. Run only this file. Rule: it may change locators and waits only. It must never change an expected value. If an expected value does not match the page, leave it and report it as a possible bug, with what the page shows."

## What Claude got wrong, and how I caught it (before → after)
1. Fixed wait. Before: `waitForTimeout(1500)` in the pop-up step. How I caught it: "Line 15 uses waitForTimeout(1500), a fixed wait. That breaks my rule 5… In our main suite, pop-ups opened more than 3 s late." After: waits for the screen or the "Ok" pop-up, up to 5 s for a late pop-up.
2. Only one occasion checked. Before: only "Birthday". How I caught it: "My prompt asked for the occasion buttons, but the test checks only "Birthday"." After: Birthday, Holiday, Anniversary and Custom Dated, read from the Dev page.
3. The cross-account test never ran. Before: 5 results for 6 tests; Claude had added a new name, TEST_PASSWORD_2, so the test skipped. How I caught it: "The run shows 5 tests, but I asked for 6. Where is the cross-account test?" After: both values in .env; it passed 6 of 6 in the stability runs.
4. Half a test unproven. "The break changed the refusal text, so the refusal half can fail. The control half (A's own token returns 1 Recipient) was never broken."
5. A break-it that proved nothing. "It was already red before the change, so breaking it proves nothing. It has never been seen passing."
6. Wrong country in the login: the old scroll step picked Italy once ("you selected worng country"). After: the Search box; India in 4 of 4 checked runs.

## Findings on Dev
- Defect: "Allow Recipient(s) to share this Classic LifeWink" shows on a Classic LifeWink form; it should not. Confirmed by me in the trace; evidence: marked screenshot (saved-reports/, no trace).
- Security suggestion: GraphQL introspection answers on Dev (the Contact field list). Not a requirement; asked the dev lead.

## Blockers and decisions (roles only)
- Request 1 (dev lead): sent 3 Dec. CI answer: after a Dev deploy, the developers post in the team channel; then I start the run.
- Request 2 (DM): branch and CI secret owner, expected 4 Dec.
- Request 3 (project manager): approved ("all the testing approved", Dev build); in writing and limits to confirm.
- Days 2 and 3 not done yet (my choice, release on Monday).

## Numbers (as recorded)
- Smoke tests: 2 UI (create-classic-start passes; classic-allow-share fails on the confirmed defect) and 6 API.
- API first run: 4 passed, 1 failed (introspection), 1 skipped (cross-account).
- Stability: 26 passed, 6 failed, 0 flaky in both rounds (counts include login and seed steps); the 6 failures are the 2 known findings, 3 times each.
- Break-it: 6 of 6 API tests went red with a wrong value.
- Healer: 0 lines changed.
- CI: level 1 (workflow file and CI-PLAN.md; check-secrets clean).
- Still open: the cross-account control break and the introspection test.fail() change.
