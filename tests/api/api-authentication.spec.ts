// Smoke test (read only): sends only one GET with a fake token.
// spec: openapi.yaml (GET /api/user)
// seed: tests/seed.spec.ts
import { test, expect } from '@playwright/test';

test.use({ storageState: { cookies: [], origins: [] } });

test.describe('API authentication', () => {
  test('Verify an invalid API token returns a 401 Unauthorized response', async ({ request }) => {
    // 2. Send GET /api/user with a fake token
    const response = await request.get('/api/user', {
      headers: { Authorization: 'Token invalid-token-for-test' },
    });

    // Response status is 401
    expect(response.status()).toBe(401);

    // Body is JSON with an 'errors' object; each value is an array of non-empty strings
    const body = await response.json();
    expect(typeof body.errors).toBe('object');
    expect(body.errors).not.toBeNull();
    const entries = Object.entries(body.errors as Record<string, unknown>);
    expect(entries.length).toBeGreaterThan(0);
    for (const [, messages] of entries) {
      expect(Array.isArray(messages)).toBe(true);
      const list = messages as unknown[];
      expect(list.length).toBeGreaterThanOrEqual(1);
      for (const m of list) {
        expect(typeof m).toBe('string');
        expect((m as string).trim().length).toBeGreaterThan(0);
      }
    }
  });
});
