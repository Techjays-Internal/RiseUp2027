**Task:** Use the `playwright-test-generator` agent to write tests for scenarios 1 and 2 from `specs/smoke-plan.md` in `tests/ui/`. Then run them once using `npx playwright test tests/ui`.

**Rules:**
- Tests must be read-only.
- Use role and label locators.
- Check what the user must see, using real values shown on the page.
- Never open `.env` or access passwords.
- Do not create, edit, or delete application data.
- Do not review the tests or list their weaknesses. I will review them.

**Hand back:**
1. The generated test files.
2. The test execution result.
3. One line explaining what each test proves.
