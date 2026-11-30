Task: create a separate Playwright project in this folder for the FinOps DEV app, for my 5 read-only smoke picks in ../week-1/finops-smoke-picks.md. Set up one role only: an AP user. Write the set-up and folder layout only, no tests yet.
Material: ../week-1/finops-smoke-picks.md and ../FINOPS-SMOKE-TEST-REFERENCE.md (sections 9 and 12 only, for the known bugs and smoke ideas).
Rules:
- Read BASE_URL from .env. Never open .env, and never write the DEV or UAT address or the client's name in any file (section 2 of the reference file stays out of this project).
- Login is manual: give me one command that opens the browser at BASE_URL, waits while I log in by hand with SSO, then saves the session to .auth/ap-user.json. Never type a password, never click SSO or MFA, and never open the session file.
- If the saved session has expired (the tests land on a login or Microsoft sign-in page), stop at once with the message "Session expired: run <the login command> again". No retry, and no attempt to log in.
- Tests only read: no upload, email, edit, assign, status, archive, comments or delete. Opening a ticket writes a line in FinOps Monitoring: note it as the only known side effect.
- No checks on counter values or row order, because DEV is shared.
- Put .env and .auth/ in .gitignore. Do not commit or push.
- Do not review the set-up or list its risks: I review it.
Hand back: the folder layout, the login command I run, and the .env names I must fill in myself.
