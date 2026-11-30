**Task:** Use the `playwright-test-planner` agent to write a detailed test plan for these 7 Conduit smoke tests only. Save it as `specs/smoke-plan.md`.

**Smoke tests:**

1. Member login: Verify the member can log in and access the home page.
2. Global Feed: Verify the Global Feed displays a list of articles.
3. Article details and comments: Verify a member can open an article and see its title, author, and comments.
4. Pagination: Verify the member can move between feed pages and see different articles.
5. Moderator access: Verify a moderator can open the Moderation page and see reported comments.
6. Member access restriction: Verify a normal member cannot access the Moderation page.
7. API authentication: Verify an invalid API token returns a 401 Unauthorized response.

**Rules:**
- Every scenario must be read-only.
- If a test requires changing data, write "needs the write list" and stop that scenario.
- Use what the browser page shows, not the application's code.
- Use the saved login session for the member account.
- For moderator testing, use the moderator's saved login session from the moderator seed file `tests/seed.role2.spec.ts`. Do not open .env or access passwords.
- Never expose passwords, tokens, or keys.
- Do not create, edit, or delete any application data.
- Do not review the plan or list its risks. I will review it myself.

**Hand back:**
1. The saved test plan.
2. The number of scenarios included.
3. Any scenarios that could not be completed.
