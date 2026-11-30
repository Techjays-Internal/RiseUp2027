**Task:** Write one smoke test that checks the page where a Beloved starts creating a Classic LifeWink opens and shows what it should. Save it in tests/ui/create-classic-start.spec.ts and run it once.

**Material:**
- Log in as TEST_USER, a registered Beloved who already has one Recipient.
- Path: roles page → "Create your LifeWinks" → Classic home (tabs My LifeWinks, Contacts, Create, Support, Switch) → "Create" tab.
- The Create page should show the "Dated" and "Undated" tabs and the occasion buttons, such as "Birthday".
- First-visit tutorial pop-ups have a "Don't show this again" box and an "Ok" button.
- The app is Flutter web: turn on semantics before using any locator. Without it, Playwright sees no buttons.
- Use my helpers in ../project-context/existing-smoke/tests/helpers/:
  - flutter.ts: openApp, enableSemantics;
  - login.ts: phone login; the 5-digit code boxes are typed by screen position;
  - session.ts: reuse the saved login, don't log in again each time.
- The texts the app shows are in ../project-context/existing-smoke/tests/data/strings.json.
- Look at the page with your browser tools before writing the test.

**Rules:**
- Dev only (BASE_URL), never STG or production.
- The phone and the Dev code come only from TEST_USER and TEST_PASSWORD in this folder's .env; do not use the loadEnvFile line in login.ts or read any file outside this bootcamp folder.
- The test only opens the Create page and checks what it shows. It never clicks Continue, Save or anything else that creates or changes data. Closing a first-visit tutorial pop-up with "Ok" is fine.
- Do not touch: Send Now Exception, "My Beloved has Passed", Delete account, payments, AI chat or voice, or other people's data.
- Use role and label locators (getByRole); use screen positions only where the helpers already do.
- Never open .env or print the code.
- Run it once, with no retries and no loops.
- If something unexpected appears (a payment screen, an error, a pop-up you don't know), stop and tell me. Don't click through it.
- Do not review the test or list its weaknesses: I review it.

**Hand back:** the test, the run result, and in one line what the test proves.
