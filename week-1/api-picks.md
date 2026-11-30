# API picks (W1D4, 3 Dec), in my words

1. Login (Cognito InitiateAuth + RespondToAuthChallenge, Dev test code from .env): 200 and a token comes back. Why: every other call needs it; if login breaks, nobody can use the app.

2. GraphQL query contactsByOwnerIdAndContactType (my test Beloved, contactType RECIPIENT, read only): 200 and the list has exactly my Recipient "QATestDaniel Grace" with contactType RECIPIENT. Why: Contacts and Create LifeWink need the Recipient list; a 200 with an empty list would be a real failure.

3. GET recipient/credit/user-credits (my user id, userType beloved): 200 and complimentary credits = 75. Why: AI LifeWinks depend on credits; a wrong number means people are charged or blocked wrongly.

4. Error case, cross-account (W-API-08): Beloved B asks for Beloved A's contacts with B's own token. Must come back: no A Recipients. Plus a control: the same query with A's token returns A's Recipient, so "empty" cannot come from a dead server. Why: one family must never see another family's data.

## After coaching
- Pick 3: 75 is not a balance. The test reads complementary_credit_recipient, the setting for free credits a new Recipient gets (BA rule, 16 Nov: new Recipients 75, older ones keep 100). AI chats do not change it. It is an admin setting, so if an admin changes it the test should fail, because the rule changed. Keep exact 75.
- Pick 4: Beloved B is added to .env by me as TEST_USER_2. Checked on Dev, 3 Dec: B asking for A's Recipients comes back status 200 but with error "Unauthorized" and no data, so it is refused. The test must check: errors contains "Unauthorized" AND no contact items, plus the control: A's own token returns A's 1 Recipient. Do not check only the status, because the refusal also comes back as 200.
