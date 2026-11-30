// API smoke tests (read only): only GET requests, plus one login call to get a member token.
// They create, change and delete nothing. The token stays in memory: it is never printed, logged or saved.
// Spec: /openapi.yaml on the test environment.
import { test, expect, type APIRequestContext } from '@playwright/test';
import { totp } from '../helpers/totp';

// No saved login: each request carries only what the test sends.
test.use({ storageState: { cookies: [], origins: [] } });

// Logs in as the member (TEST_USER) through the API and returns the token. Values come from .env via process.env.
async function memberToken(request: APIRequestContext): Promise<string> {
  const email = process.env.TEST_USER;
  const password = process.env.TEST_PASSWORD;
  if (!email || !password) throw new Error('TEST_USER or TEST_PASSWORD is empty. Type the values in .env.');

  const login = await request.post('/api/users/login', { data: { user: { email, password } } });
  expect(login.status(), 'login status').toBe(200);
  const body = await login.json();

  // Two-step sign-in: the app asks for a 6-digit code.
  if (body.mfa?.required) {
    const secret = process.env.TEST_TOTP_SECRET;
    if (!secret) throw new Error('The API asks for a code, but TEST_TOTP_SECRET is empty in .env.');
    const second = await request.post('/api/users/login/mfa', { data: { mfa: { token: body.mfa.token, code: totp(secret) } } });
    expect(second.status(), 'second login step status').toBe(200);
    return (await second.json()).user.token;
  }
  return body.user.token;
}

test.describe('API smoke', () => {
  test('GET /api/tags returns 200 and a list of tag names', async ({ request }) => {
    const response = await request.get('/api/tags');
    expect(response.status()).toBe(200);

    const body = await response.json();
    expect(Array.isArray(body.tags)).toBe(true);
    expect(body.tags.length).toBeGreaterThan(0);
    for (const tag of body.tags) {
      expect(typeof tag).toBe('string');
      expect(tag.trim().length).toBeGreaterThan(0);
    }
  });

  test('GET /api/articles returns 200 and articles with a title, author and description', async ({ request }) => {
    const response = await request.get('/api/articles');
    expect(response.status()).toBe(200);

    const body = await response.json();
    expect(Array.isArray(body.articles)).toBe(true);
    expect(body.articles.length).toBeGreaterThan(0);
    for (const article of body.articles) {
      expect(typeof article.title).toBe('string');
      expect(article.title.trim().length).toBeGreaterThan(0);
      expect(typeof article.description).toBe('string');
      expect(article.description.trim().length).toBeGreaterThan(0);
      expect(typeof article.author?.username).toBe('string');
      expect(article.author.username.trim().length).toBeGreaterThan(0);
    }
  });

  test('GET /api/moderation/reports with a member token returns 403', async ({ request }) => {
    const token = await memberToken(request);
    const response = await request.get('/api/moderation/reports', {
      headers: { Authorization: `Token ${token}` },
    });
    expect(response.status()).toBe(403);

    // The body is an error object, not the reports list.
    const body = await response.json();
    expect(typeof body.errors).toBe('object');
    expect(body.errors).not.toBeNull();
    expect(body.reports).toBeUndefined();
  });
});
