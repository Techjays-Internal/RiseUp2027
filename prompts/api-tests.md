**Task:** Write API smoke tests for these 3 checks only. Save them in `tests/api/smoke-api.spec.ts` and run them once.

1. **GET /api/tags** – Expect 200 OK and a list of tags containing tag names. This is important because the application needs tags to display and filter articles.
2. **GET /api/articles** – Expect 200 OK and at least one article with a title, author, and description. This is important because reading articles is a main feature.
3. **GET /api/moderation/reports** – Use a normal member token and expect 403 Forbidden. This is important because normal members must not access moderator-only reports.

**Material:** Use the API documentation at `http://127.0.0.1:4310/openapi.yaml`. Get a member token by calling the login API using `process.env.TEST_USER` and `process.env.TEST_PASSWORD` inside the test.

**Rules:**
- Use only GET requests, plus the login call to get the token.
- Check the response status and required fields for each API.
- Do not expect fixed article counts or titles.
- Never print or expose a token or password.
- Never open or read `.env`.
- Do not review the tests or list their weaknesses. I will review them.
- Keep all tests read-only. Do not create, edit, or delete data.

**Hand back:** Give me the created file name, the test run result, and one simple line explaining what each test checks.
