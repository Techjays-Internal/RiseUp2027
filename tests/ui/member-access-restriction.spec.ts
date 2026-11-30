// Smoke test (read only): checks what a normal member sees. It does not click any button or link, submit a form, or log out.
// spec: Member access restriction
// seed: tests/seed.spec.ts
import { test, expect } from '@playwright/test';

test.describe('Member access restriction', () => {
  test('Verify a normal member cannot access the Moderation page', async ({ page }) => {
    // 1. Start at /. Look in the 'Main' navigation and the footer for a Moderation link.
    await page.goto('/');
    await expect(page.getByRole('navigation', { name: 'Main' }).getByRole('link', { name: 'Home' })).toBeVisible();
    await expect(page.getByRole('link', { name: 'Moderation', exact: true })).toHaveCount(0);

    // 2. Open /moderation directly.
    await page.goto('/moderation');
    await expect(page).toHaveTitle('Moderation | Conduit');
    await expect(page).toHaveURL(/\/moderation$/);
    await expect(page.getByRole('heading', { name: 'Moderation', level: 1 })).toBeVisible();
    await expect(page.getByRole('alert')).toHaveText('You do not have access to this page. Only moderators can see it.');
    await expect(page.getByRole('article')).toHaveCount(0);
  });
});
