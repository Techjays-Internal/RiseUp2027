Task: use the saved session (.auth/ap-user.json) to look at the FinOps DEV pages for my 5 picks in ../week-1/finops-smoke-picks.md, reading only, then write one test per pick in tests/ and run them once.
Material: ../week-1/finops-smoke-picks.md and ../FINOPS-SMOKE-TEST-REFERENCE.md (sections 5.3, 5.7, 5.8, 5.10, 9 and 12 only).
Rules:
- All my set-up rules still apply: read BASE_URL from .env by name; never open .env or the session file; never type a password or click SSO or MFA; if the session has expired, stop with "Session expired: run the login command again"; no checks on counter values or row order; no DEV or UAT address or client name in any file; do not commit or push.
- Read the reserved invoice number only as process.env.TEST_INVOICE_NO. Never write the number in a file, a log or the hand-back.
- If that invoice is not found, or is not Posted, stop with "Reserved test invoice changed". Do not pick another invoice.
- The only clicks allowed are menu links, the views dropdown, the search box and opening the reserved ticket. No upload, email, edit, assign, status, approve, post, void, archive, comment or delete.
- Known bugs in section 9 are not new failures: if a test hits one, name the bug from section 9 in the hand-back and do not change the test to hide it.
- Use role and label locators, no CSS classes, ids, nth-child or XPath. Use web-first assertions, no waitForTimeout.
- No guessing: if you are not sure what a page shows, write "?" in the hand-back.
- If a test fails, do not change it and do not run it again: report the test name and the error.
- Do not review the tests or list their weaknesses: I review them.
Hand back: the test files, the run result, and every "?".
