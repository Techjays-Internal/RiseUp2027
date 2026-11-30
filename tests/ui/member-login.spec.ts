// Smoke test (read only): opens the home page with the saved member session
// and checks the signed-in menu. It does not click anything, type in any form, or log out.
// spec: member login smoke plan
// seed: tests/seed.spec.ts
import { test, expect } from '@playwright/test';

test.describe('Member login', () => {
  test('Verify the member can log in and access the home page', async ({ page }) => {
    // 1. Open /
    await page.goto('/');
    await expect(page).toHaveTitle('Home | Conduit');

    // 2. Find the member and Settings links in the Main navigation
    const nav = page.getByRole('navigation', { name: 'Main' });
    const memberLink = nav.getByRole('link', { name: 'smoke-member' });
    await expect(memberLink).toBeVisible();
    await expect(memberLink).toHaveAttribute('href', '/profile/smoke-member');
    await expect(nav.getByRole('link', { name: 'Settings' })).toBeVisible();

    // 3. Check New Article and Home links
    await expect(nav.getByRole('link', { name: 'New Article' })).toBeVisible();
    await expect(nav.getByRole('link', { name: 'Home' })).toBeVisible();
  });
});
