**Task:** Change tests/auth.setup.ts so it logs in to our app, saves the session, then run npx playwright test --project=setup once.

**Material:** Our login is in ../project-context/existing-smoke/tests/helpers/login.ts (the functions toCodeScreenBlind and submitCodeBlind) and flutter.ts (enableSemantics). Reuse that way in, at a 1440×900 window:
- Landing page → "Continue with LifeWink WebApp".
- Onboarding: 3 × next → tick the Terms box → Continue.
- "Log In or Sign Up": country picker → India (+91) → phone → Send code.
- Code screen: type the 5-digit code into the first box → Verify.
- Wait until the page leaves the login screens (the roles page), then turn on semantics.

Everything up to and including typing the code must run with semantics OFF and by screen position, because Flutter hides the code input when semantics is on. If the run fails, read test-results/ (error-context.md and the screenshot) to see where it stopped.

**Rules:**
- The phone and the Dev code come only from TEST_USER and TEST_PASSWORD in this folder's .env, read as process.env.
- Do not use the loadEnvFile line in login.ts, and do not read any file outside this bootcamp folder.
- Never open .env, and never type or print the code yourself.
- Dev only. Run it once, with no retries and no loops.
- If something unexpected appears, stop and tell me.
- Do not review the login step or list its risks: I check it.

**Hand back:** the run result, and which steps you changed.
