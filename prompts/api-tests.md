Task: update tests/api/smoke-api.spec.ts so it has exactly these API smoke tests, then run it once:
1. Login: the Cognito login call returns 200 and a token.
2. Profile (keep the existing profile test): status 200, isSuccess true, own userId, and my name, phone and first Recipient as the test checks now.
3. Contacts: GraphQL query contactsByOwnerIdAndContactType for TEST_USER, contactType RECIPIENT: status 200, and the list has exactly my Recipient "QATestDaniel Grace" with contactType RECIPIENT.
4. Credits: GET recipient/credit/user-credits (my user id, userType beloved): status 200 and complementary_credit_recipient = 75.
5. Cross-account (error case): TEST_USER_2 asks for TEST_USER's contacts with its own token: errors contains "Unauthorized" AND no contact items. Control: TEST_USER's own token returns its 1 Recipient.
6. Introspection (keep the existing test): { __type(name: "Contact") { fields { name } } } must come back empty (null). Expected to fail on Dev today: a real security finding.

Rules:
- Only GraphQL queries and GET requests, plus the login call. No mutations.
- Get tokens inside the test by calling the login API with process.env.TEST_USER, process.env.TEST_USER_2, the Dev code and COGNITO_CLIENT_ID from process.env.
- No phone number written in the test file. Line 121 has one: compare with process.env.TEST_USER instead.
- Trace: line 15 already has test.use({ trace: 'off' }), but the last run still saved a trace.zip for this file. Find out why (for example, "Show trace viewer" in the VS Code Testing panel may turn traces on), tell me the cause, and make sure this run saves no trace for this file. After the run, check that no new trace.zip was created for it.
- Check the status, the key fields and the error case. Status alone is never enough: the refusal in test 5 also comes back as 200.
- Never print a token, the Dev code or a password. Never open .env.
- Attach each request and response to the report with the token removed.
- Do not review the tests or list their weaknesses: I review them.

Hand back: the file, the run result (passed/failed counts), the cause of the saved trace and the trace check after the run, and one line per test on what it checks.
