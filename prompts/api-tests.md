Task: write API smoke tests for these checks only:
1. GET /api/articles/how-to-write-a-good-bug-report/comments: 200, and the list has the comment "Please add the browser version too." by practice-editor.
2. GET /api/profiles/arjun-sec: 200, with username arjun-sec and the bio "Application security. Threat models over coffee."
3. GET /api/articles?author=arjun-sec: 200, and the list includes the 4 known arjun-sec articles, including "Session timeouts".
4. Error case: GET the moderation reports endpoint with the member's token: 403, and no reported comments in the answer.
Save them in tests/api/smoke-api.spec.ts and run them once.
Material: the API docs at /openapi.yaml on the test environment. Check each path against the docs first; if a path is different, use the one in the docs and tell me. Get the member's token by calling the login API with process.env.TEST_USER and process.env.TEST_PASSWORD inside the test.
Rules: only GET requests, plus the login call. Check the status, the key fields and the error case. Never print a token or a password. Never open .env. Don't review the tests or list their weaknesses: I'll review them myself.
Hand back: the file, the run result, and one line per test on what it checks.
