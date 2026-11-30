import { test, expect, type APIRequestContext } from '@playwright/test';

// API smoke tests (LifeWink Dev). Read only: the Cognito login call, GraphQL queries and REST GET requests.
// No mutations: nothing is created, changed, deleted, sent or paid.
// Tokens, the Dev code and the login secrets are never printed or saved. Every attachment has them removed.
//
// Values from .env (Claude never sees them; the code only names them):
//   TEST_USER / TEST_PASSWORD        phone (with or without +91) and Dev code of the main test user
//   TEST_USER_2 / TEST_PASSWORD_2    phone and Dev code of a second user (only for the cross-account test)
//   COGNITO_CLIENT_ID                public Dev app client id
//   COGNITO_REGION                   optional, default us-east-2

// No trace for API tests: a trace records request headers, so it would hold the token (seen 3 Dec 2026).
// The request and response are attached to the report instead, with the token removed.
test.use({ trace: 'off' });

const GRAPHQL_URL = 'https://zh6vpibiqbc6rl2ik7m4p7zsua.appsync-api.us-east-2.amazonaws.com/graphql';
const REST_URL = 'https://ok8t01mwib.execute-api.us-east-1.amazonaws.com/dev'; // seen in the app's own calls (3 Dec)
const COGNITO_URL = `https://cognito-idp.${process.env.COGNITO_REGION || 'us-east-2'}.amazonaws.com/`;

type User = { phone: string; code: string; label: string };
type Session = { token: string; sub: string };

const user1 = (): User => ({ phone: process.env.TEST_USER ?? '', code: process.env.TEST_PASSWORD ?? '', label: 'TEST_USER' });
const user2 = (): User => ({ phone: process.env.TEST_USER_2 ?? '', code: process.env.TEST_PASSWORD_2 ?? '', label: 'TEST_USER_2' });

/** The app logs in with India (+91), so a phone without "+" gets +91 in front. */
const fullPhone = (phone: string) => (phone.startsWith('+') ? phone : `+91${phone}`);

// ---------- keeping secrets out of the report ----------

const knownTokens: string[] = [];

/** Removes every known token and anything that looks like a token (JWT) from a text. */
function hideSecrets(text: string): string {
  let out = text;
  for (const t of knownTokens) out = out.split(t).join('[token removed]');
  return out.replace(/eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]+/g, '[token removed]');
}

const parseJson = (text: string): any => { try { return JSON.parse(text); } catch { return text; } };

async function attach(name: string, value: unknown) {
  await test.info().attach(name, { contentType: 'application/json', body: hideSecrets(JSON.stringify(value, null, 2)) });
}

// ---------- login (Cognito CUSTOM_AUTH) ----------

/** One Cognito call. The attached request never shows the code, the session or the phone; the response never shows tokens. */
async function cognito(request: APIRequestContext, action: string, body: Record<string, any>, name: string) {
  const res = await request.post(COGNITO_URL, {
    headers: { 'Content-Type': 'application/x-amz-json-1.1', 'X-Amz-Target': `AWSCognitoIdentityProviderService.${action}` },
    data: JSON.stringify(body),
  });
  const json = parseJson(await res.text());
  const safeBody = JSON.parse(JSON.stringify(body));
  if (safeBody.AuthParameters?.USERNAME) safeBody.AuthParameters.USERNAME = '[phone removed]';
  if (safeBody.ChallengeResponses) safeBody.ChallengeResponses = { USERNAME: '[removed]', ANSWER: '[code removed]' };
  if (safeBody.Session) safeBody.Session = '[session removed]';
  if (safeBody.ClientId) safeBody.ClientId = '[client id from .env]';
  const safeJson = typeof json === 'object' && json ? JSON.parse(JSON.stringify(json)) : json;
  if (safeJson?.Session) safeJson.Session = '[session removed]';
  if (safeJson?.ChallengeParameters) safeJson.ChallengeParameters = '[removed]';
  if (safeJson?.AuthenticationResult) {
    for (const k of ['AccessToken', 'IdToken', 'RefreshToken']) if (safeJson.AuthenticationResult[k]) safeJson.AuthenticationResult[k] = '[token removed]';
  }
  await attach(`${name} - request`, { method: 'POST', url: COGNITO_URL, target: action, body: safeBody });
  await attach(`${name} - response`, { status: res.status(), body: safeJson });
  return { res, json };
}

/** Logs in with phone + Dev code. Returns the HTTP statuses of both calls and the access token (kept in memory only). */
async function logIn(request: APIRequestContext, user: User) {
  if (!user.phone || !user.code) throw new Error(`${user.label} or its Dev code is empty. Open .env in VS Code and type the values there.`);
  const clientId = process.env.COGNITO_CLIENT_ID;
  if (!clientId) throw new Error('COGNITO_CLIENT_ID is empty. Add the Dev app client id to .env.');
  const username = fullPhone(user.phone);

  const start = await cognito(request, 'InitiateAuth',
    { AuthFlow: 'CUSTOM_AUTH', ClientId: clientId, AuthParameters: { USERNAME: username } }, `${user.label} login 1 (InitiateAuth)`);
  const done = await cognito(request, 'RespondToAuthChallenge', {
    ChallengeName: 'CUSTOM_CHALLENGE',
    ClientId: clientId,
    Session: start.json?.Session,
    ChallengeResponses: { USERNAME: start.json?.ChallengeParameters?.USERNAME ?? username, ANSWER: user.code },
  }, `${user.label} login 2 (RespondToAuthChallenge)`);

  const token: string = done.json?.AuthenticationResult?.AccessToken ?? '';
  if (token) knownTokens.push(token);
  return { startStatus: start.res.status(), challenge: start.json?.ChallengeName, doneStatus: done.res.status(), token };
}

/** The user id ("sub") inside a token. */
const subOf = (token: string): string => JSON.parse(Buffer.from(token.split('.')[1], 'base64url').toString('utf8')).sub;

// One login per user per run (each login may send an SMS on Dev).
const sessions = new Map<string, Session>();

async function session(request: APIRequestContext, user: User): Promise<Session> {
  const saved = sessions.get(user.label);
  if (saved) return saved;
  const login = await logIn(request, user);
  if (!login.token) throw new Error(`${user.label} login did not return a token (statuses ${login.startStatus}/${login.doneStatus}).`);
  const s = { token: login.token, sub: subOf(login.token) };
  sessions.set(user.label, s);
  return s;
}

// ---------- calls ----------

async function graphql(request: APIRequestContext, token: string, name: string, query: string, variables?: object) {
  const body = variables ? { query, variables } : { query };
  const res = await request.post(GRAPHQL_URL, {
    headers: { Authorization: `Bearer ${token}`, 'Content-Type': 'application/json' },
    data: body,
  });
  const json = parseJson(await res.text());
  await attach(`${name} - request`, { method: 'POST', url: GRAPHQL_URL, headers: { Authorization: 'Bearer [token removed]' }, body });
  await attach(`${name} - response`, { status: res.status(), body: json });
  return { res, json };
}

async function restGet(request: APIRequestContext, token: string, name: string, path: string, params: Record<string, string>) {
  const url = `${REST_URL}${path}?${new URLSearchParams(params)}`;
  const res = await request.get(url, { headers: { Authorization: `Bearer ${token}`, 'Content-Type': 'application/json' } });
  const json = parseJson(await res.text());
  await attach(`${name} - request`, { method: 'GET', url, headers: { Authorization: 'Bearer [token removed]' } });
  await attach(`${name} - response`, { status: res.status(), body: json });
  return { res, json };
}

/** Finds a key anywhere in a JSON answer (the REST answer may wrap its fields, e.g. in "data"). */
function findKey(value: any, key: string): any {
  if (value && typeof value === 'object') {
    if (key in value) return value[key];
    for (const v of Object.values(value)) { const found = findKey(v, key); if (found !== undefined) return found; }
  }
  return undefined;
}

// The contacts query, as the app sends it (seen 3 Dec 2026), without the app's extra filters.
const CONTACTS_QUERY = `query contactsByOwnerIdAndContactType($ownerId: ID!, $contactType: String!) {
  contactsByOwnerIdAndContactType(ownerId: $ownerId, contactType: { eq: $contactType }) {
    items { id ownerId name contactType }
  }
}`;

// ---------- tests ----------

test.describe('API smoke (Dev, read only)', () => {
  test('login: the Cognito login call returns 200 and a token', async ({ request }) => {
    const login = await logIn(request, user1());

    expect(login.startStatus).toBe(200);
    expect(login.challenge).toBe('CUSTOM_CHALLENGE');
    expect(login.doneStatus).toBe(200);
    expect(login.token.split('.'), 'the answer must hold a token (JWT: 3 parts)').toHaveLength(3);
    expect(subOf(login.token), 'the token must hold a user id (sub)').toBeTruthy();

    sessions.set('TEST_USER', { token: login.token, sub: subOf(login.token) }); // the next tests reuse this login
  });

  test('profile of TEST_USER: status, own id, name, phone and first Recipient', async ({ request }) => {
    const me = await session(request, user1());
    const data = JSON.stringify(JSON.stringify({ ownerId: me.sub })); // a GraphQL string that holds JSON
    const query =
      `query CustomQuery { customQuery(input: {queryName: "getUserSummary", data: ${data}}) ` +
      `{ statusCode isSuccess message data error } }`;

    const { res, json } = await graphql(request, me.token, 'getUserSummary', query);

    expect(res.status()).toBe(200);
    const result = json?.data?.customQuery;
    expect(result?.isSuccess).toBe(true);
    expect(typeof result?.data).toBe('string');

    const summary = JSON.parse(result.data);
    expect(summary.userId).toBe(me.sub);
    expect(summary.fullName).toBe('QATest Aurora Grace');
    expect(summary.phoneNumber).toBe(fullPhone(process.env.TEST_USER ?? ''));
    expect(summary.freeRecipientName).toBe('QATestDaniel Grace');
  });

  test('contacts: TEST_USER has exactly one Recipient, "QATestDaniel Grace"', async ({ request }) => {
    const me = await session(request, user1());

    const { res, json } = await graphql(request, me.token, 'contacts (RECIPIENT)', CONTACTS_QUERY,
      { ownerId: me.sub, contactType: 'RECIPIENT' });

    expect(res.status()).toBe(200);
    expect(json?.errors, 'no GraphQL errors').toBeUndefined();
    const items = json?.data?.contactsByOwnerIdAndContactType?.items ?? [];
    expect(items.map((c: any) => ({ name: c.name, contactType: c.contactType })))
      .toEqual([{ name: 'QATestDaniel Grace', contactType: 'RECIPIENT' }]);
  });

  test('credits: user-credits for TEST_USER (beloved) has complementary_credit_recipient = 75', async ({ request }) => {
    const me = await session(request, user1());

    const { res, json } = await restGet(request, me.token, 'user-credits', '/recipient/credit/user-credits',
      { user_id: me.sub, userType: 'beloved' }); // the server asks for "userType" (400 MISSING_USER_TYPE without it)

    expect(res.status()).toBe(200);
    expect(findKey(json, 'complementary_credit_recipient')).toBe(75);
  });

  test("cross-account: TEST_USER_2 cannot read TEST_USER's contacts", async ({ request }) => {
    test.skip(!process.env.TEST_USER_2 || !process.env.TEST_PASSWORD_2, 'TEST_USER_2 or TEST_PASSWORD_2 is empty in .env.');
    const me = await session(request, user1());
    const other = await session(request, user2());
    const variables = { ownerId: me.sub, contactType: 'RECIPIENT' };

    // Error case: the other user's token asks for TEST_USER's contacts.
    const refused = await graphql(request, other.token, 'contacts with TEST_USER_2 token (must be refused)', CONTACTS_QUERY, variables);
    expect(refused.res.status()).toBe(200); // AppSync answers a refusal with 200 too, so the body decides
    expect(JSON.stringify(refused.json?.errors ?? [])).toContain('Unauthorized');
    expect(refused.json?.data?.contactsByOwnerIdAndContactType?.items ?? [], 'no contact items for another user').toHaveLength(0);

    // Control: TEST_USER's own token gets its 1 Recipient.
    const own = await graphql(request, me.token, 'contacts with own token (control)', CONTACTS_QUERY, variables);
    expect(own.res.status()).toBe(200);
    const items = own.json?.data?.contactsByOwnerIdAndContactType?.items ?? [];
    expect(items.map((c: any) => c.name)).toEqual(['QATestDaniel Grace']);
  });

  // Security finding: red on Dev today (3 Dec 2026), because Dev answers introspection with the field list.
  test('GraphQL schema introspection is switched off', async ({ request }) => {
    const me = await session(request, user1());

    const { json } = await graphql(request, me.token, 'introspection', '{ __type(name: "Contact") { fields { name } } }');

    expect(json?.data?.__type ?? null, 'Introspection should be off: data.__type must be empty (null)').toBeNull();
  });
});
