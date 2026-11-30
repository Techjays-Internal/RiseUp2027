import { test, expect, type APIRequestContext } from '@playwright/test';
import { totp } from '../helpers/totp';

// Signs in as the member through the API and returns the token. The token stays in memory only.
async function memberToken(request: APIRequestContext): Promise<string> {
  const login = await request.post('/api/users/login', {
    data: { user: { email: process.env.TEST_USER, password: process.env.TEST_PASSWORD } },
  });
  expect(login.status()).toBe(200);
  const body = await login.json();
  if (body.user?.token) return body.user.token;

  // Two-step sign-in, only when the environment has it switched on.
  expect(body.mfa?.required).toBe(true);
  const secret = process.env.TEST_TOTP_SECRET;
  if (!secret) throw new Error('The API asks for a 6-digit code, but TEST_TOTP_SECRET is empty.');
  const mfa = await request.post('/api/users/login/mfa', { data: { mfa: { token: body.mfa.token, code: totp(secret) } } });
  expect(mfa.status()).toBe(200);
  return (await mfa.json()).user.token;
}

test.describe('API smoke', () => {
  test('comments on a known article include the practice-editor comment', async ({ request }) => {
    const res = await request.get('/api/articles/how-to-write-a-good-bug-report/comments');
    expect(res.status()).toBe(200);
    const { comments } = await res.json();
    expect(comments).toEqual(
      expect.arrayContaining([
        expect.objectContaining({
          body: 'Please add the browser version too.',
          author: expect.objectContaining({ username: 'practice-editor' }),
        }),
      ]),
    );
  });

  test('the arjun-sec profile has the right username and bio', async ({ request }) => {
    const res = await request.get('/api/profiles/arjun-sec');
    expect(res.status()).toBe(200);
    const { profile } = await res.json();
    expect(profile.username).toBe('arjun-sec');
    expect(profile.bio).toBe('Application security. Threat models over coffee.');
  });

  test('the article list by arjun-sec includes the 4 known articles', async ({ request }) => {
    const res = await request.get('/api/articles', { params: { author: 'arjun-sec' } });
    expect(res.status()).toBe(200);
    const { articles } = await res.json();
    const titles = articles.map((a: { title: string }) => a.title);
    expect(titles).toEqual(
      expect.arrayContaining(['Session timeouts', 'Rate limits and brute force', 'Secrets in CI', 'Threat modelling a login page']),
    );
    for (const a of articles) expect(a.author.username).toBe('arjun-sec');
  });

  test('a member gets 403 and no reported comments from the moderation reports', async ({ request }) => {
    const token = await memberToken(request);
    const res = await request.get('/api/moderation/reports', { headers: { Authorization: `Token ${token}` } });
    expect(res.status()).toBe(403);
    const body = await res.json();
    expect(body.errors).toBeDefined();
    expect(body.reports).toBeUndefined();
    expect(body.reportsCount).toBeUndefined();
    const text = JSON.stringify(body);
    for (const comment of [
      'BUY CHEAP FOLLOWERS NOW at followers-shop.example',
      'Visit my site for free test tools!!! tools-free.example',
      'This is useless, who writes this.',
      'Anyone watching the match tonight?',
    ]) {
      expect(text).not.toContain(comment);
    }
  });
});
