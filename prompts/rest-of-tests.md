**Task:** Use the `playwright-test-generator` agent to write tests for the 4 remaining scenarios in `specs/smoke-plan.md`:

1. Pagination – member can move between feed pages and see different articles.
2. Moderator access – moderator can open the Moderation page and see reported comments.
3. Member access restriction – a normal member cannot access the Moderation page.
4. API authentication – an invalid API token returns a 401 Unauthorized response.

Create one test file per scenario:
- Scenario 4: `tests/ui/pagination.spec.ts`
- Scenario 5: `tests/ui/moderation.role2.spec.ts`
- Scenario 6: `tests/ui/member-access-restriction.spec.ts`
- Scenario 7: `tests/api/api-authentication.spec.ts`

**Material:** Use `specs/smoke-plan.md` and the Conduit practice app through browser tools for UI tests. Use the API description file specified in the project plan for scenario 7. Do not use browser tools for the API test.

**Rules:**
- All tests must be read-only. Do not create, edit, or delete data.
- Use role and label locators.
- Check what the user should actually see, using real values from the application.
- For the pagination test, do not expect fixed article titles, authors, or dates. Instead, check that page 1 and page 2 display articles and that the articles are different between the two pages.
- Use the saved `smoke-member` session for member tests and `smoke-moderator` session for the moderator test.
- Never open or read `.env` or expose credentials.
- Do not review the tests or list their weaknesses. I will review them.

**Hand back:** Give me the created file names, the result of running all tests once, and one simple line explaining what each test checks.
